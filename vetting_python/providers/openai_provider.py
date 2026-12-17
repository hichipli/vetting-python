"""
OpenAI-compatible provider for the VETTING framework.

Works with OpenAI and with any server that speaks the OpenAI Chat Completions API:
VIABLE, Ollama, LM Studio, vLLM, OpenRouter, Groq, DeepSeek, Together, Mistral, xAI, ...
Use ``create_provider("ollama")`` (or ``"ollama/llama3.2"`` in ``Vetting``) for presets.
"""

import logging
import os
import re
from urllib.parse import urlsplit
from typing import List, Dict, Optional, Set, Tuple

from ..core.models import ChatMessage, ModelConfig, Usage, Provider, ProviderError
from ._common import post_with_param_fixes, estimate_cost

logger = logging.getLogger(__name__)

# Some local reasoning models put their chain of thought inline; never show it or verify it.
_THINK_RE = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)


class OpenAIProvider(Provider):
    """Provider for OpenAI and OpenAI-compatible Chat Completions endpoints."""

    # Price per 1M tokens (input, output) in USD, standard tier, prompts under 272K tokens
    # (openai pricing page, 2026-12). Unlisted models report cost 0.0; add entries to track them.
    MODEL_PRICING = {
        "gpt-6.3-astra": (8.0, 40.0),
        "gpt-6.2-astra": (8.0, 40.0),
        "gpt-6-astra": (10.0, 50.0),
        "gpt-6.2-sol": (2.0, 10.0),
        "gpt-6.1-sol": (2.0, 10.0),
        "gpt-6-sol": (2.0, 10.0),
        "gpt-6.1-terra": (1.0, 5.0),
        "gpt-6-luna": (0.1, 0.5),
        "gpt-5.6-sol": (5.0, 30.0),
        "gpt-5.6-terra": (2.0, 12.0),
        "gpt-5.6-luna": (0.2, 1.2),
        "gpt-5.5": (5.0, 30.0),
        "gpt-5.4": (2.5, 15.0),
        "gpt-5.4-mini": (0.75, 4.5),
        "gpt-5.4-nano": (0.2, 1.25),
        # Shut down by OpenAI on 2027-01-14 (replacement: gpt-6-luna)
        "gpt-4.1": (2.0, 8.0),
        "gpt-4.1-mini": (0.4, 1.6),
        "gpt-4o": (2.5, 10.0),
        "gpt-4o-mini": (0.15, 0.6),
        # VIABLE aliases (VIABLE rates)
        "viable-1": (2.0, 12.0),
        "viable-2": (0.3, 2.5),
        "viable-3": (0.1, 0.5),
    }

    MODEL_ALIASES: Dict[str, str] = {}

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.openai.com/v1",
        max_retries: int = 3,
        timeout: int = 60,
        organization: Optional[str] = None,
        name: str = "openai",
    ):
        """
        Args:
            api_key: API key. For api.openai.com defaults to $OPENAI_API_KEY.
                     Local servers (Ollama, LM Studio, vLLM) need none.
            base_url: API base URL ending in /v1 (or the server's equivalent)
            max_retries: Retries for rate limits, server errors and network errors
            timeout: Request timeout in seconds
            organization: OpenAI organization ID (optional)
            name: Label used in error messages and logs
        """
        self.base_url = base_url.rstrip("/")
        if api_key is None and self.base_url == "https://api.openai.com/v1":
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("No OpenAI API key: pass api_key=... or set OPENAI_API_KEY")
        self.api_key = api_key
        self.max_retries = max_retries
        self.timeout = timeout
        self.organization = organization
        self.name = name
        # Local servers (Ollama, LM Studio, vLLM) cost nothing per token.
        self._local = urlsplit(self.base_url).hostname in ("localhost", "127.0.0.1", "::1")
        self._param_fixes: Dict[str, Set[str]] = {}

        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"
        if organization:
            self.headers["OpenAI-Organization"] = organization

    def __repr__(self) -> str:  # never show the key
        return f"OpenAIProvider(name={self.name!r}, base_url={self.base_url!r})"

    async def generate_response(
        self,
        messages: List[ChatMessage],
        model_config: ModelConfig,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Usage, bool]:
        """Return (content, usage, flagged). flagged is True when the model refused."""
        model_id = self._resolve_model_alias(model_config.model_id)

        api_messages = []
        if system_prompt:
            api_messages.append({"role": "system", "content": system_prompt})
        api_messages.extend(msg.to_dict() for msg in messages)

        body = {**model_config.to_dict(), "model": model_id, "messages": api_messages}
        data = await post_with_param_fixes(
            self.name, model_id, self._param_fixes.setdefault(model_id, set()),
            f"{self.base_url}/chat/completions", self.headers, body, self.timeout, self.max_retries,
        )

        try:
            choice = data["choices"][0]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"{self.name} returned an unexpected response: {str(data)[:200]}", self.name)
        message = choice.get("message") or {}
        content = _THINK_RE.sub("", message.get("content") or "")
        refused = bool(message.get("refusal")) or choice.get("finish_reason") == "content_filter"

        if not content.strip() and not refused:
            if choice.get("finish_reason") == "length":
                raise ProviderError(
                    f"{self.name} model {model_id} used all max_tokens ({model_config.max_tokens}) "
                    "before writing a reply. Reasoning models count thinking toward this "
                    "budget: raise max_tokens.", self.name)
            raise ProviderError(f"{self.name} model {model_id} returned an empty reply", self.name)

        usage_data = data.get("usage") or {}
        prompt_tokens = usage_data.get("prompt_tokens", 0)
        completion_tokens = usage_data.get("completion_tokens", 0)
        usage = Usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=usage_data.get("total_tokens", prompt_tokens + completion_tokens),
        )
        return content, usage, refused

    def calculate_cost(self, model_id: str, usage: Usage) -> float:
        """Estimated cost in USD (0.0 for local servers and models without a price)."""
        if self._local:
            return 0.0
        return estimate_cost(self.name, self.MODEL_PRICING,
                             self._resolve_model_alias(model_id), usage)

    def get_model_aliases(self) -> Dict[str, str]:
        """Get mapping of model aliases to actual model IDs."""
        return self.MODEL_ALIASES.copy()

    def _resolve_model_alias(self, model_id: str) -> str:
        return self.MODEL_ALIASES.get(model_id, model_id)

    def get_supported_models(self) -> List[str]:
        """Models with built-in pricing (any model the endpoint serves will work)."""
        return list(self.MODEL_PRICING.keys()) + list(self.MODEL_ALIASES.keys())
