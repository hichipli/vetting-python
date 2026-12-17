"""
Google Gemini provider for the VETTING framework (Generative Language API over HTTP).
"""

import logging
import os
from typing import List, Dict, Optional, Any, Tuple

from ..core.models import ChatMessage, ModelConfig, Usage, Provider, ProviderError
from ._common import post_json, estimate_cost

logger = logging.getLogger(__name__)

_BLOCKED = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


class GeminiProvider(Provider):
    """Provider for Google Gemini models."""

    # Price per 1M tokens (input, output incl. thinking) in USD, paid tier (Gemini pricing
    # page, 2026-12). Unlisted models report cost 0.0; add entries here to track them.
    MODEL_PRICING: Dict[str, Tuple[float, float]] = {
        "gemini-4-carbon": (4.0, 20.0),
        "gemini-4-neon": (3.0, 15.0),
        "gemini-4-hydrogen": (1.5, 7.5),
        "gemini-3.8-flash": (1.5, 7.5),  # 0.75 / 3.75 until 2026-12-31
        "gemini-3.6-flash": (1.5, 7.5),  # 0.75 / 3.75 until 2026-12-31
        "gemini-3.5-flash-lite": (0.3, 2.5),
        "gemini-3.1-flash-lite": (0.25, 1.5),
    }

    MODEL_ALIASES: Dict[str, str] = {}

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://generativelanguage.googleapis.com",
        max_retries: int = 3,
        timeout: int = 60
    ):
        """
        Args:
            api_key: Google AI API key (defaults to $GEMINI_API_KEY or $GOOGLE_API_KEY)
            base_url: API base URL
            max_retries: Retries for rate limits, server errors and network errors
            timeout: Request timeout in seconds
        """
        api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("No Gemini API key: pass api_key=... or set GEMINI_API_KEY")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.timeout = timeout
        # Key goes in a header, not the URL, so it never ends up in logs or error messages.
        self.headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}

    def __repr__(self) -> str:  # never show the key
        return f"GeminiProvider(base_url={self.base_url!r})"

    async def generate_response(
        self,
        messages: List[ChatMessage],
        model_config: ModelConfig,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Usage, bool]:
        """Return (content, usage, flagged). flagged is True when Gemini blocked the reply."""
        model_id = self._resolve_model_alias(model_config.model_id)

        generation_config: Dict[str, Any] = {"maxOutputTokens": model_config.max_tokens}
        if model_config.temperature is not None:
            generation_config["temperature"] = model_config.temperature
        if model_config.top_p is not None:
            generation_config["topP"] = model_config.top_p

        body: Dict[str, Any] = {
            "contents": self._convert_messages_to_gemini_format(messages),
            "generationConfig": generation_config,
        }
        system_parts = [system_prompt] if system_prompt else []
        system_parts += [m.content for m in messages if m.role == "system"]
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        data = await post_json(
            "gemini", f"{self.base_url}/v1beta/models/{model_id}:generateContent",
            self.headers, body, self.timeout, self.max_retries,
        )

        candidates = data.get("candidates") or []
        candidate = candidates[0] if candidates else {}
        parts = (candidate.get("content") or {}).get("parts") or []
        content = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        finish = candidate.get("finishReason")
        blocked = bool((data.get("promptFeedback") or {}).get("blockReason")) or finish in _BLOCKED

        if not content.strip() and not blocked:
            if finish == "MAX_TOKENS":
                raise ProviderError(
                    f"gemini model {model_id} used all max_tokens ({model_config.max_tokens}) "
                    "before writing a reply. Thinking models count thinking toward this "
                    "budget: raise max_tokens.", "gemini")
            raise ProviderError(f"gemini model {model_id} returned an empty reply", "gemini")

        meta = data.get("usageMetadata") or {}
        prompt_tokens = meta.get("promptTokenCount", 0)
        # Thinking tokens are billed as output.
        completion_tokens = meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0)
        usage = Usage(prompt_tokens, completion_tokens, prompt_tokens + completion_tokens)
        return content, usage, blocked

    def _convert_messages_to_gemini_format(self, messages: List[ChatMessage]) -> List[Dict[str, Any]]:
        """User/assistant messages as Gemini contents (assistant -> model), user first."""
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages if m.role in ("user", "assistant")
        ]
        if contents and contents[0]["role"] != "user":
            contents.insert(0, {"role": "user", "parts": [{"text": "Please continue our conversation."}]})
        return contents

    def calculate_cost(self, model_id: str, usage: Usage) -> float:
        """Estimated cost in USD (0.0 for models without a price)."""
        return estimate_cost("gemini", self.MODEL_PRICING, self._resolve_model_alias(model_id), usage)

    def get_model_aliases(self) -> Dict[str, str]:
        """Get mapping of model aliases to actual model IDs."""
        return self.MODEL_ALIASES.copy()

    def _resolve_model_alias(self, model_id: str) -> str:
        return self.MODEL_ALIASES.get(model_id, model_id)

    def get_supported_models(self) -> List[str]:
        """Models with built-in pricing, plus aliases."""
        return list(self.MODEL_PRICING.keys()) + list(self.MODEL_ALIASES.keys())
