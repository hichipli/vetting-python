"""
Data models for the VETTING framework.

This module defines the core data structures used throughout the framework,
including configuration objects, message formats, and response structures.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Any, Literal, Tuple
from enum import Enum
from abc import ABC, abstractmethod
import time


# Shown to the user when no draft passes verification (fail closed, as in the paper's
# deployment: only verified responses are released). Override with VettingConfig.fallback_message,
# or set on_fail="last_draft" to return the last (unverified) draft instead.
DEFAULT_FALLBACK_MESSAGE = (
    "I'm not able to help with that request as it's worded. "
    "Could you rephrase it, or tell me what you've tried so far?"
)


class VettingError(Exception):
    """Base class for errors raised by the VETTING framework."""


class ProviderError(VettingError):
    """An LLM provider call failed (bad key, unknown model, network error, ...)."""

    def __init__(self, message: str, provider: str = "", status: Optional[int] = None):
        super().__init__(message)
        self.provider = provider
        self.status = status


class StopReason(Enum):
    """Enumeration of possible stop reasons for the vetting process."""
    VERIFICATION_PASSED = "VERIFICATION_PASSED"
    MAX_ATTEMPTS_REACHED = "MAX_ATTEMPTS_REACHED"
    SAFETY_TRIGGERED = "SAFETY_TRIGGERED"
    GENERATION_ERROR = "GENERATION_ERROR"
    VERIFICATION_ERROR = "VERIFICATION_ERROR"
    NOT_APPLICABLE_CHAT_MODE = "NOT_APPLICABLE_CHAT_MODE"


@dataclass
class Usage:
    """Token usage information for LLM calls."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    
    def __add__(self, other: 'Usage') -> 'Usage':
        """Add two Usage objects together."""
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens
        )


@dataclass
class ModelConfig:
    """Configuration for a specific model."""
    model_id: str
    temperature: Optional[float] = 0.7  # None = provider default (needed by some reasoning models)
    max_tokens: int = 1024
    top_p: Optional[float] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API calls."""
        config: Dict[str, Any] = {"model": self.model_id, "max_tokens": self.max_tokens}

        if self.temperature is not None:
            config["temperature"] = self.temperature
        if self.top_p is not None:
            config["top_p"] = self.top_p
        if self.frequency_penalty is not None:
            config["frequency_penalty"] = self.frequency_penalty
        if self.presence_penalty is not None:
            config["presence_penalty"] = self.presence_penalty
            
        return config


@dataclass
class ChatMessage:
    """Represents a chat message in the conversation."""
    role: Literal["user", "assistant", "system"]
    content: str
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary format for API calls."""
        return {"role": self.role, "content": self.content}


@dataclass
class ContextItem:
    """Context item for educational vetting scenarios."""
    question: Dict[str, Any]
    answer_key: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        """Validate context item structure."""
        if not isinstance(self.question, dict) or "text" not in self.question:
            raise ValueError("Context item question must be a dict with 'text' field")


@dataclass
class VettingConfig:
    """Complete configuration for the VETTING framework."""
    
    # Required configurations
    chat_model: ModelConfig
    verification_model: Optional[ModelConfig] = None
    
    # Mode selection
    mode: Literal["chat", "vetting"] = "vetting"
    
    # Retry configuration
    max_attempts: int = 3
    
    # System prompts
    chat_system_prompt: Optional[str] = None
    verification_system_prompt: Optional[str] = None
    
    # Context for educational scenarios
    context_items: Optional[List[ContextItem]] = None
    
    # Session tracking
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    
    # Safety settings
    enable_safety_prefix: bool = True
    enable_educational_rules: bool = True

    # What to return when no draft passes verification:
    #   "fallback"   -> fallback_message (default; nothing unverified reaches the user)
    #   "last_draft" -> the last rejected draft, marked verification_passed=False. Keeps the
    #                   conversation going, but can show exactly what the policy forbids.
    on_fail: Literal["fallback", "last_draft"] = "fallback"
    fallback_message: str = DEFAULT_FALLBACK_MESSAGE

    def __post_init__(self):
        """Validate configuration after initialization."""
        # Accept plain dicts, e.g. chat_model={"model_id": "gpt-6-luna"}
        if isinstance(self.chat_model, dict):
            self.chat_model = ModelConfig(**self.chat_model)
        if isinstance(self.verification_model, dict):
            self.verification_model = ModelConfig(**self.verification_model)
        if self.context_items:
            self.context_items = [
                item if isinstance(item, ContextItem) else ContextItem(**item)
                for item in self.context_items
            ]
        if self.mode not in ("chat", "vetting"):
            raise ValueError(f"mode must be 'chat' or 'vetting', got {self.mode!r}")
        if not 1 <= self.max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10")
        if self.on_fail not in ("fallback", "last_draft"):
            raise ValueError(f"on_fail must be 'fallback' or 'last_draft', got {self.on_fail!r}")
        if self.on_fail == "fallback" and not self.fallback_message:
            raise ValueError("fallback_message must be non-empty (or use on_fail='last_draft')")
        if self.mode == "vetting" and self.verification_model is None:
            # Use same model as chat by default
            self.verification_model = ModelConfig(
                model_id=self.chat_model.model_id,
                temperature=0.1,  # Lower temperature for verification
                max_tokens=512    # Fewer tokens needed for verification
            )


@dataclass
class VerificationResult:
    """Result of the verification process for a single attempt."""
    passed: bool
    verification_output: str
    attempt_number: int
    requires_attention: bool = False
    usage: Optional[Usage] = None
    cost: float = 0.0


@dataclass 
class AttemptDetail:
    """Detailed information about a single generation attempt."""
    attempt_number: int
    chat_response: str
    verification_passed: bool
    verification_output: str
    requires_attention: bool = False
    chat_usage: Optional[Usage] = None
    verification_usage: Optional[Usage] = None
    chat_cost: float = 0.0
    verification_cost: float = 0.0


@dataclass
class VettingResponse:
    """Complete response from the VETTING framework."""
    
    # Core response
    content: str
    mode: Literal["chat", "vetting"]
    
    # Safety signals
    requires_attention: bool = False
    
    # Verification details (only for vetting mode)
    verification_passed: Optional[bool] = None
    attempt_count: int = 1
    stop_reason: Optional[StopReason] = None
    attempts: Optional[List[AttemptDetail]] = None
    
    # Usage and cost tracking
    chat_usage: Optional[Usage] = None
    verification_usage: Optional[Usage] = None
    total_usage: Optional[Usage] = None
    total_cost: float = 0.0
    
    # Metadata
    processing_time_ms: Optional[float] = None
    timestamp: Optional[str] = None
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    chat_model_used: Optional[str] = None
    verification_model_used: Optional[str] = None
    fallback_used: bool = False  # True when content is the fallback message, not a model draft

    def __post_init__(self):
        """Set default values after initialization."""
        if self.timestamp is None:
            self.timestamp = str(int(time.time()))
            
        # Calculate total usage if components are available
        if self.chat_usage and self.verification_usage and self.total_usage is None:
            self.total_usage = self.chat_usage + self.verification_usage
        elif self.chat_usage and not self.verification_usage and self.total_usage is None:
            self.total_usage = self.chat_usage

    def explain(self) -> str:
        """Human-readable trace of what happened, for notebooks and debugging."""
        reason = self.stop_reason.value if self.stop_reason else "?"
        lines = [f"mode={self.mode}  stop_reason={reason}  attempts={self.attempt_count}"
                 f"  passed={self.verification_passed}  fallback_used={self.fallback_used}"
                 f"  requires_attention={self.requires_attention}  cost=${self.total_cost:.6f}"]
        for a in self.attempts or []:
            verdict = "PASS" if a.verification_passed else f"rejected - {a.verification_output}"
            lines.append(f"  #{a.attempt_number} draft: {a.chat_response!r}")
            lines.append(f"     verifier: {verdict}")
        status = ("verified" if self.verification_passed else "fallback" if self.fallback_used
                  else "UNVERIFIED" if self.mode == "vetting" else "not checked (chat mode)")
        lines.append(f"final ({status}): {self.content!r}")
        return "\n".join(lines)


class Provider(ABC):
    """Abstract base class for LLM providers."""
    
    @abstractmethod
    async def generate_response(
        self,
        messages: List[ChatMessage],
        model_config: ModelConfig,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Usage, bool]:
        """
        Generate a response from the LLM.
        
        Args:
            messages: List of chat messages
            model_config: Model configuration
            system_prompt: Optional system prompt to prepend
            
        Returns:
            Tuple of (response_content, usage, requires_attention)
        """
        pass
    
    @abstractmethod
    def calculate_cost(self, model_id: str, usage: Usage) -> float:
        """Calculate the cost for a given model and usage."""
        pass
    
    @abstractmethod
    def get_model_aliases(self) -> Dict[str, str]:
        """Get mapping of model aliases to actual model IDs."""
        pass