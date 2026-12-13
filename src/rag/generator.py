"""Grounded answer drafting via Groq — context-only, token-thrifty.

Does not choose citation URL or last-updated date (formatter owns those).
Skips the LLM when retrieved values are ``unavailable`` or context is empty.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal

from src import config
from src.guardrails import prompts
from src.rag.llm import LLMError, chat_text

CompleteFn = Callable[[str, str], str]

DraftStatus = Literal["draft", "insufficient", "error"]


@dataclass(frozen=True)
class DraftResult:
    status: DraftStatus
    text: str | None = None
    reason: str = ""
    context: str = ""
    chunks_used: tuple[dict[str, Any], ...] = ()


def _chunk_unavailable(chunk: dict[str, Any]) -> bool:
    value = chunk.get("value")
    if isinstance(value, str) and value.strip().lower() == "unavailable":
        return True
    text = (chunk.get("text") or "").strip().lower()
    return "unavailable" in text and len(text) < 80


def context_is_unanswerable(chunks: list[dict[str, Any]]) -> bool:
    """True when there is nothing factual to ground an answer on."""
    if not chunks:
        return True
    return all(_chunk_unavailable(c) for c in chunks)


def build_context(
    chunks: list[dict[str, Any]],
    *,
    max_chars: int | None = None,
    max_chunks: int = 4,
) -> str:
    """Pack retrieved chunk text for the generator — top hit first, hard char cap.

    Primary retrieval returns one chunk (or one per requested attribute on
    multi-attribute single-scheme queries); truncate so generator prompts stay
    small under Groq TPM limits.
    """
    limit = max_chars if max_chars is not None else config.LLM_CONTEXT_CHARS
    parts: list[str] = []
    used = 0
    for chunk in chunks[:max_chunks]:
        text = (chunk.get("text") or "").strip()
        if not text or _chunk_unavailable(chunk):
            continue
        # Drop metadata the model must not invent from (URL/date live in formatter).
        remaining = limit - used
        if remaining <= 0:
            break
        snippet = text if len(text) <= remaining else text[: remaining - 1].rstrip() + "…"
        parts.append(snippet)
        used += len(snippet) + 1
    return "\n".join(parts)


def _default_complete(system: str, user: str) -> str:
    return chat_text(
        system=system,
        user=user,
        max_tokens=config.LLM_MAX_TOKENS_GENERATE,
    )


def generate_draft(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    complete: CompleteFn | None = None,
    strict_reason: str | None = None,
) -> DraftResult:
    """Draft ≤3 factual sentences from retrieved chunks only."""
    if context_is_unanswerable(chunks):
        return DraftResult(
            status="insufficient",
            reason="no usable retrieved context or field unavailable",
        )

    context = build_context(chunks)
    if not context.strip():
        return DraftResult(
            status="insufficient",
            reason="empty context after truncation",
        )

    system = prompts.generator_system_prompt()
    if strict_reason:
        user = prompts.stricter_generator_user_prompt(
            question=question,
            context=context,
            validator_reason=strict_reason,
        )
    else:
        user = prompts.generator_user_prompt(question=question, context=context)

    runner = complete or _default_complete
    try:
        raw = runner(system, user)
    except LLMError as exc:
        return DraftResult(status="error", reason=str(exc), context=context)

    text = (raw or "").strip()
    if not text or text.upper() == "INSUFFICIENT" or text.upper().startswith(
        "INSUFFICIENT"
    ):
        return DraftResult(
            status="insufficient",
            reason="model reported insufficient context",
            context=context,
            chunks_used=tuple(chunks[:4]),
        )

    return DraftResult(
        status="draft",
        text=text,
        context=context,
        chunks_used=tuple(chunks[:4]),
        reason="ok",
    )
