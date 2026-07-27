"""LLM client protocol + Phase-8 implementations.

Phase 8 wires the minimum viable client: a `LiteLLMClient` that calls a provider via
LiteLLM's async completion API, plus an `EchoLLMClient` for tests and offline dev.
The full router / cost tracker / fallback chain arrives in Phase 9.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from utl_shared.observability import get_logger

_log = get_logger(__name__)

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult: ...


class EchoLLMClient:
    """Deterministic client used by tests and by dev environments with no API key.

    Returns the last user turn prefixed with a canned lead-in so downstream tests can
    assert the reply reached persistence without depending on a real provider.
    """

    def __init__(self, *, model: str = "echo/reply-1", provider: str = "echo") -> None:
        self._model = model
        self._provider = provider

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        reply = f"[echo] you said: {last_user}".strip()
        return LLMResult(
            text=reply[: max(1, max_tokens * 4)],
            model=self._model,
            provider=self._provider,
            prompt_tokens=sum(len(m.content.split()) for m in messages),
            completion_tokens=len(reply.split()),
        )


class LiteLLMClient:
    """Thin adapter over `litellm.acompletion`.

    Provider is inferred from the model string (e.g. `openai/gpt-4o-mini`) per LiteLLM
    conventions. Errors are logged with the correlation id and re-raised so the
    consumer nack path fires.
    """

    def __init__(self, *, api_base: str | None = None, extra: dict[str, Any] | None = None) -> None:
        self._api_base = api_base
        self._extra = extra or {}

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResult:
        # Deferred import so the ai-worker test suite doesn't pay the litellm import cost
        # (nor need it installed) when only the EchoLLMClient path is exercised.
        import litellm

        payload = [{"role": m.role, "content": m.content} for m in messages]
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": payload,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **self._extra,
        }
        if self._api_base is not None:
            kwargs["api_base"] = self._api_base

        response = await litellm.acompletion(**kwargs)

        choice = response["choices"][0]["message"]["content"] or ""
        usage = response.get("usage") or {}
        provider = model.split("/", 1)[0] if "/" in model else "openai"
        return LLMResult(
            text=choice.strip(),
            model=response.get("model", model),
            provider=provider,
            prompt_tokens=int(usage.get("prompt_tokens", 0) or 0),
            completion_tokens=int(usage.get("completion_tokens", 0) or 0),
            raw={"id": response.get("id"), "usage": dict(usage)},
        )


__all__ = ["EchoLLMClient", "LLMClient", "LLMMessage", "LLMResult", "LiteLLMClient"]
