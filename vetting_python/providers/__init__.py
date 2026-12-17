"""
LLM providers for the VETTING framework.

``create_provider(name)`` builds a provider by platform name. Anything that speaks the
OpenAI Chat Completions API works through ``OpenAIProvider`` (pass ``base_url``).
"""

import os
from typing import Optional, Tuple

from ..core.models import Provider
from .openai_provider import OpenAIProvider
from .claude_provider import ClaudeProvider
from .gemini_provider import GeminiProvider

# OpenAI-compatible platforms: name -> (base URL, API key environment variable or None)
OPENAI_COMPATIBLE = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "viable": ("https://api.viablelab.org/v1", "VIABLE_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "deepseek": ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY"),
    "together": ("https://api.together.xyz/v1", "TOGETHER_API_KEY"),
    "mistral": ("https://api.mistral.ai/v1", "MISTRAL_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
    # Local servers: no key needed
    "ollama": ("http://localhost:11434/v1", None),
    "lmstudio": ("http://localhost:1234/v1", None),
    "vllm": ("http://localhost:8000/v1", None),
}
_ALIASES = {"anthropic": "claude", "google": "gemini"}
PROVIDER_NAMES = sorted(list(OPENAI_COMPATIBLE) + ["claude", "anthropic", "gemini", "google"])


def create_provider(
    name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    **kwargs,
) -> Provider:
    """
    Build a provider by platform name.

    Keys come from ``api_key`` or the platform's usual environment variable
    (OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, VIABLE_API_KEY, ...). The server
    address comes from ``base_url``, else ``<NAME>_BASE_URL`` (OLLAMA_BASE_URL,
    VLLM_BASE_URL, OPENAI_BASE_URL, ANTHROPIC_BASE_URL, ...), else the platform default,
    so a container or batch job can point at another machine without code changes.

    Examples:
        create_provider("openai")
        create_provider("ollama", base_url="http://gpu-box:11434/v1")
        create_provider("claude", api_key="sk-ant-...")
    """
    key = name.lower()
    key = _ALIASES.get(key, key)
    env_prefix = {"claude": "ANTHROPIC", "gemini": "GEMINI"}.get(key, key.upper())
    base_url = base_url or os.getenv(f"{env_prefix}_BASE_URL")
    if key == "claude":
        return ClaudeProvider(api_key=api_key, **({"base_url": base_url} if base_url else {}), **kwargs)
    if key == "gemini":
        return GeminiProvider(api_key=api_key, **({"base_url": base_url} if base_url else {}), **kwargs)
    if key not in OPENAI_COMPATIBLE:
        raise ValueError(
            f"Unknown provider {name!r}. Use one of: {', '.join(PROVIDER_NAMES)}; "
            "or OpenAIProvider(base_url=...) for any other OpenAI-compatible server."
        )
    default_url, env_var = OPENAI_COMPATIBLE[key]
    # Local servers need no key, but take one if set (e.g. vLLM started with --api-key).
    api_key = api_key or os.getenv(env_var or f"{env_prefix}_API_KEY")
    if env_var and not api_key:
        raise ValueError(f"No API key for {key}: pass api_key=... or set {env_var}")
    return OpenAIProvider(api_key=api_key, base_url=base_url or default_url, name=key, **kwargs)


def parse_model_spec(spec: str) -> Tuple[str, str]:
    """Split "provider/model" (e.g. "ollama/llama3.2", "openrouter/meta-llama/llama-3.3-70b")."""
    provider, sep, model = spec.partition("/")
    if not sep or not provider or not model:
        raise ValueError(
            f"Model must look like 'provider/model', e.g. 'openai/gpt-6-luna' or "
            f"'ollama/llama3.2'; got {spec!r}. Providers: {', '.join(PROVIDER_NAMES)}"
        )
    return provider, model


__all__ = [
    "OpenAIProvider", "ClaudeProvider", "GeminiProvider",
    "create_provider", "parse_model_spec", "OPENAI_COMPATIBLE", "PROVIDER_NAMES",
]
