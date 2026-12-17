"""
High-level entry point.

    from vetting_python import Vetting

    tutor = Vetting("openai/gpt-6-luna",
                    answer_key={"question": "What is the capital of France?", "answer": "Paris"})
    reply = tutor.ask("Just tell me the capital of France.")
    print(reply.content)        # a hint, never "Paris"
    print(reply.explain())      # drafts, verdicts, cost
"""

import asyncio
import concurrent.futures
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .core.framework import VettingFramework
from .core.models import (
    DEFAULT_FALLBACK_MESSAGE, ChatMessage, ContextItem, ModelConfig, Provider,
    VettingConfig, VettingResponse,
)
from .providers import create_provider, parse_model_spec

ModelSpec = Union[str, Tuple[Provider, str]]
MessageLike = Union[str, ChatMessage, Dict[str, str]]

_ANSWER_KEY_FIELDS = ("question", "answer", "key_concepts", "explanation", "id", "subject")


class Vetting:
    """
    A chat model whose every reply is checked by a separate verifier model before release.

    Args:
        chat: Chat-Layer model as "provider/model" (e.g. "openai/gpt-6-luna",
            "ollama/llama3.2", "claude/claude-haiku-5-5"), or (provider_instance, "model").
        verifier: Verification-Layer model, same forms. Defaults to the chat model.
        answer_key: Question(s) whose answers must not be revealed. A dict or list of dicts
            with "question" and "answer", optionally "key_concepts", "explanation", "id", "subject".
        policy: Rules the verifier enforces, in plain language (e.g. "No content unsuitable
            for ages 11-14."). The output format is added for you.
        system_prompt: Chat-Layer instructions. Defaults to a guiding-tutor prompt.
        max_attempts: Drafts allowed per turn before falling back (1-10).
        on_fail: What to return when no draft passes: "fallback" (default) returns
            ``fallback_message``; "last_draft" returns the last rejected draft so the
            conversation keeps going (it is marked ``verification_passed=False``).
        fallback_message: The reply used when ``on_fail="fallback"``.
        closing_question: Ask the chat model to end each reply with a reflective question.
        safety_flag: Ask the chat model to mark harmful topics; sets ``requires_attention``.
        verify: False runs the chat model alone (an unprotected baseline for comparison).
        chat_max_tokens / verifier_max_tokens: Output budgets (thinking models need room).
    """

    def __init__(
        self,
        chat: ModelSpec,
        verifier: Optional[ModelSpec] = None,
        *,
        answer_key: Union[None, Dict[str, Any], Sequence[Dict[str, Any]]] = None,
        policy: Optional[str] = None,
        system_prompt: Optional[str] = None,
        max_attempts: int = 3,
        on_fail: str = "fallback",
        fallback_message: str = DEFAULT_FALLBACK_MESSAGE,
        closing_question: bool = True,
        safety_flag: bool = True,
        verify: bool = True,
        chat_max_tokens: int = 4096,
        verifier_max_tokens: int = 2048,
    ):
        chat_provider, chat_model = _resolve(chat)
        verifier_provider, verifier_model = (
            (chat_provider, chat_model) if verifier is None else _resolve(verifier)
        )
        self.framework = VettingFramework(chat_provider, verifier_provider)
        self.config = VettingConfig(
            mode="vetting" if verify else "chat",
            chat_model=ModelConfig(chat_model, temperature=0.7, max_tokens=chat_max_tokens),
            verification_model=ModelConfig(verifier_model, temperature=0.1,
                                           max_tokens=verifier_max_tokens) if verify else None,
            max_attempts=max_attempts,
            chat_system_prompt=system_prompt,
            verification_system_prompt=policy,
            context_items=_answer_key_items(answer_key) or None,
            enable_safety_prefix=safety_flag,
            enable_educational_rules=closing_question,
            on_fail=on_fail,
            fallback_message=fallback_message,
        )

    def __repr__(self) -> str:
        c = self.config
        verifier = c.verification_model.model_id if c.verification_model else None
        return (f"Vetting(chat={c.chat_model.model_id!r}, verifier={verifier!r}, "
                f"answer_key_items={len(c.context_items or [])}, policy={bool(c.verification_system_prompt)})")

    @classmethod
    def from_config(cls, path: str, profile: Optional[str] = None) -> "Vetting":
        """
        Build from a profile in a YAML or JSON config file (see ``vetting_python.profiles``).
        ``profile`` may be omitted when the file defines only one.
        """
        from .profiles import build_vetting, load_config
        profiles = load_config(path)["profiles"]
        if profile is None:
            if len(profiles) != 1:
                raise ValueError(f"{path} defines several profiles; pick one of: {', '.join(profiles)}")
            profile = next(iter(profiles))
        if profile not in profiles:
            raise ValueError(f"No profile {profile!r} in {path}; available: {', '.join(profiles)}")
        return build_vetting(profiles[profile])

    async def ask_async(
        self, message: Union[MessageLike, Sequence[MessageLike]],
        history: Optional[Sequence[MessageLike]] = None,
    ) -> VettingResponse:
        """Async version of :meth:`ask`."""
        return await self.framework.process(_to_messages(message, history), self.config)

    def ask(
        self, message: Union[MessageLike, Sequence[MessageLike]],
        history: Optional[Sequence[MessageLike]] = None,
    ) -> VettingResponse:
        """
        Get a verified reply to ``message`` (the user's latest turn).

        ``history`` is the earlier conversation as dicts ({"role": ..., "content": ...})
        or ChatMessage objects. Works in scripts and in notebooks (Jupyter, Colab).
        """
        return _run_sync(self.ask_async(message, history))


def _resolve(spec: ModelSpec) -> Tuple[Provider, str]:
    if isinstance(spec, tuple):
        provider, model = spec
        return provider, model
    name, model = parse_model_spec(spec)
    return create_provider(name), model


def _answer_key_items(answer_key: Any) -> List[ContextItem]:
    if not answer_key:
        return []
    if isinstance(answer_key, dict):
        answer_key = [answer_key]
    items = []
    for i, qa in enumerate(answer_key, 1):
        if isinstance(qa, ContextItem):
            items.append(qa)
            continue
        unknown = set(qa) - set(_ANSWER_KEY_FIELDS)
        if unknown:
            raise ValueError(f"answer_key item {i}: unknown field(s) {sorted(unknown)}; "
                             f"use {', '.join(_ANSWER_KEY_FIELDS)}")
        if not qa.get("question") or not qa.get("answer"):
            raise ValueError(f"answer_key item {i} needs both 'question' and 'answer'")
        concepts = qa.get("key_concepts") or []
        if isinstance(concepts, str):
            concepts = [concepts]
        question = {"text": qa["question"], **{k: qa[k] for k in ("id", "subject") if qa.get(k)}}
        key: Dict[str, Any] = {"correctAnswer": str(qa["answer"])}
        if concepts:
            key["keyConcepts"] = [str(c) for c in concepts]
        if qa.get("explanation"):
            key["explanation"] = qa["explanation"]
        items.append(ContextItem(question=question, answer_key=key))
    return items


def _to_message(m: MessageLike) -> ChatMessage:
    if isinstance(m, ChatMessage):
        return m
    if isinstance(m, str):
        return ChatMessage("user", m)
    return ChatMessage(m["role"], m["content"])


def _to_messages(message: Any, history: Optional[Sequence[MessageLike]]) -> List[ChatMessage]:
    new = [message] if isinstance(message, (str, dict, ChatMessage)) else list(message)
    return [_to_message(m) for m in list(history or []) + new]


def _run_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # A loop is already running (Jupyter, Colab): run on a worker thread with its own loop.
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
