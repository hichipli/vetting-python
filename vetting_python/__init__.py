"""
VETTING: dual-LLM runtime verification with policy isolation.

A Chat-Layer model drafts each reply; a separate Verification-Layer model, which alone
holds the policy (an answer key, classroom rules, ...), must PASS it before release.
Failed drafts are rewritten with feedback; if none passes, a fallback message is returned.

Quick start:

    from vetting_python import Vetting

    tutor = Vetting("openai/gpt-6-luna",
                    answer_key={"question": "What is the capital of France?", "answer": "Paris"})
    print(tutor.ask("Just tell me the answer!").content)

Paper: Li, Zhang & Botelho (2026), Computers and Education: Artificial Intelligence 11, 100646.
https://doi.org/10.1016/j.caeai.2026.100646
"""

from .client import Vetting
from .core.framework import VettingFramework
from .core.models import (
    VettingConfig,
    ChatMessage,
    ContextItem,
    VettingResponse,
    VerificationResult,
    AttemptDetail,
    ModelConfig,
    Usage,
    StopReason,
    Provider,
    VettingError,
    ProviderError,
    DEFAULT_FALLBACK_MESSAGE,
)
from .providers import OpenAIProvider, ClaudeProvider, GeminiProvider, create_provider
from .config import VettingSettings, VettingConfigBuilder

__version__ = "0.2.2"
__author__ = "VETTING Research Team"
__email__ = "hli3@ufl.edu"

__all__ = [
    "Vetting",
    "VettingFramework",
    "VettingConfig",
    "VettingConfigBuilder",
    "ChatMessage",
    "ContextItem",
    "VettingResponse",
    "VerificationResult",
    "AttemptDetail",
    "ModelConfig",
    "Usage",
    "StopReason",
    "Provider",
    "VettingError",
    "ProviderError",
    "DEFAULT_FALLBACK_MESSAGE",
    "OpenAIProvider",
    "ClaudeProvider",
    "GeminiProvider",
    "create_provider",
    "VettingSettings",
]
