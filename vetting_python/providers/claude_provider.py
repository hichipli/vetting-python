"""
Anthropic Claude provider for the VETTING framework (Messages API over HTTP).
"""

import logging
import os
from typing import List, Dict, Optional, Set, Tuple

from ..core.models import ChatMessage, ModelConfig, Usage, Provider, ProviderError
from ._common import post_with_param_fixes, estimate_cost

logger = logging.getLogger(__name__)


class ClaudeProvider(Provider):
    """Provider for Anthropic Claude models."""

    # Price per 1M tokens (input, output) in USD, first-party API rates (2026-11).
    MODEL_PRICING = {
        "claude-fable-5-2": (8.0, 40.0),
        "claude-opus-5-5": (4.0, 20.0),
        "claude-opus-5": (5.0, 25.0),
        "claude-opus-4-8": (5.0, 25.0),
        "claude-opus-4-7": (5.0, 25.0),
        "claude-opus-4-6": (5.0, 25.0),
        "claude-sonnet-5-5": (2.0, 10.0),
        "claude-sonnet-5": (2.0, 10.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        "claude-haiku-5-5": (0.1, 0.5),
        "claude-haiku-4-5": (1.0, 5.0),
    }

    # Short names for the current generation.
    MODEL_ALIASES = {
        "claude-opus": "claude-opus-5-5",
        "claude-sonnet": "claude-sonnet-5-5",
        "claude-haiku": "claude-haiku-5-5",
    }

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.anthropic.com",
        max_retries: int = 3,
        timeout: int = 60,
        anthropic_version: str = "2023-06-01"
    ):
        """
        Args:
            api_key: Anthropic API key (defaults to $ANTHROPIC_API_KEY)
            base_url: API base URL
            max_retries: Retries for rate limits, server errors and network errors
            timeout: Request timeout in seconds
            anthropic_version: API version header
        """
        api_key = api_key or os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY")
        if not api_key:
            raise ValueError("No Anthropic API key: pass api_key=... or set ANTHROPIC_API_KEY")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.timeout = timeout
        self.anthropic_version = anthropic_version
        self._param_fixes: Dict[str, Set[str]] = {}
        self.headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": anthropic_version
        }

    def __repr__(self) -> str:  # never show the key
        return f"ClaudeProvider(base_url={self.base_url!r})"

    async def generate_response(
        self,
        messages: List[ChatMessage],
        model_config: ModelConfig,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Usage, bool]:
        """Return (content, usage, flagged). flagged is True when the model refused."""
        model_id = self._resolve_model_alias(model_config.model_id)

        # Claude takes system text as a parameter, not as messages.
        system_parts = [system_prompt] if system_prompt else []
        system_parts += [m.content for m in messages if m.role == "system"]

        body = {
            "model": model_id,
            "messages": self._convert_messages_to_claude_format(messages),
            "max_tokens": model_config.max_tokens,
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        if model_config.temperature is not None:
            body["temperature"] = model_config.temperature
        if model_config.top_p is not None:
            body["top_p"] = model_config.top_p

        data = await post_with_param_fixes(
            "claude", model_id, self._param_fixes.setdefault(model_id, set()),
            f"{self.base_url}/v1/messages", self.headers, body, self.timeout, self.max_retries,
        )

        content = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
        stop_reason = data.get("stop_reason")
        refused = stop_reason == "refusal"
        if not content.strip() and not refused:
            if stop_reason == "max_tokens":
                raise ProviderError(
                    f"claude model {model_id} used all max_tokens ({model_config.max_tokens}) "
                    "before writing a reply. Models that think count thinking toward this "
                    "budget: raise max_tokens.", "claude")
            raise ProviderError(f"claude model {model_id} returned an empty reply", "claude")

        usage_data = data.get("usage") or {}
        prompt_tokens = usage_data.get("input_tokens", 0)
        completion_tokens = usage_data.get("output_tokens", 0)
        usage = Usage(prompt_tokens, completion_tokens, prompt_tokens + completion_tokens)
        return content, usage, refused

    def _convert_messages_to_claude_format(self, messages: List[ChatMessage]) -> List[Dict[str, str]]:
        """User/assistant messages only (system text goes in `system`), alternating, user first."""
        return self._ensure_alternating_pattern([
            {"role": m.role, "content": m.content} for m in messages if m.role in ("user", "assistant")
        ])

    def _ensure_alternating_pattern(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """Merge consecutive same-role messages and make sure the first one is from the user."""
        result: List[Dict[str, str]] = []
        for msg in messages:
            if result and result[-1]["role"] == msg["role"]:
                result[-1] = {**result[-1], "content": result[-1]["content"] + "\n\n" + msg["content"]}
            else:
                result.append(dict(msg))
        if result and result[0]["role"] != "user":
            result.insert(0, {"role": "user", "content": "Please continue our conversation."})
        return result

    def calculate_cost(self, model_id: str, usage: Usage) -> float:
        """Estimated cost in USD (0.0 for models without a price)."""
        return estimate_cost("claude", self.MODEL_PRICING, self._resolve_model_alias(model_id), usage)

    def get_model_aliases(self) -> Dict[str, str]:
        """Get mapping of model aliases to actual model IDs."""
        return self.MODEL_ALIASES.copy()

    def _resolve_model_alias(self, model_id: str) -> str:
        return self.MODEL_ALIASES.get(model_id, model_id)

    def get_supported_models(self) -> List[str]:
        """Models with built-in pricing, plus aliases."""
        return list(self.MODEL_PRICING.keys()) + list(self.MODEL_ALIASES.keys())
