"""Thin OpenAI-compatible chat client (Groq by default).

Embeddings stay on the local sentence-transformers model. This client is only
for structured classification and grounded generation. Completions are capped
with max_tokens to respect Groq free-tier TPM/TPD limits.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from src import config


class LLMError(RuntimeError):
    """Raised when the chat provider is misconfigured or a call fails."""


@lru_cache(maxsize=1)
def get_client():
    """Build an OpenAI SDK client pointed at the configured provider."""
    provider = (config.LLM_PROVIDER or "").strip().lower()
    api_key = config.LLM_API_KEY
    if not api_key:
        raise LLMError(
            "Missing LLM API key. Set GROQ_API_KEY (or LLM_API_KEY) in .env."
        )
    if not config.LLM_MODEL:
        raise LLMError("Missing LLM_MODEL in .env.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise LLMError("Install the openai package to call the chat LLM.") from exc

    base_url = config.LLM_BASE_URL
    if not base_url and provider in {"", "groq"}:
        base_url = "https://api.groq.com/openai/v1"

    kwargs: dict[str, Any] = {
        "api_key": api_key,
        "timeout": config.LLM_TIMEOUT_SECONDS,
        "max_retries": 1,
    }
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


def _create_with_fallback(active: Any, kwargs: dict[str, Any], *, json_mode: bool) -> Any:
    call_kwargs = dict(kwargs)
    if config.LLM_REASONING_EFFORT and "gpt-oss" in (config.LLM_MODEL or "").lower():
        call_kwargs["reasoning_effort"] = config.LLM_REASONING_EFFORT
    if json_mode:
        call_kwargs["response_format"] = {"type": "json_object"}

    try:
        return active.chat.completions.create(**call_kwargs)
    except Exception:
        # Retry once without optional parameters (reasoning_effort / response_format)
        # in case the provider or model does not support them.
        if "reasoning_effort" in call_kwargs or "response_format" in call_kwargs:
            return active.chat.completions.create(**kwargs)
        raise


def _completion(
    *,
    system: str,
    user: str,
    max_tokens: int,
    temperature: float | None = None,
    json_mode: bool = False,
    client=None,
) -> str:
    active = client if client is not None else get_client()
    temp = config.LLM_TEMPERATURE if temperature is None else temperature
    kwargs: dict[str, Any] = {
        "model": config.LLM_MODEL,
        "temperature": temp,
        "max_tokens": max(16, int(max_tokens)),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    try:
        response = _create_with_fallback(active, kwargs, json_mode=json_mode)
    except LLMError:
        raise
    except Exception as exc:
        raise LLMError(f"LLM completion failed: {exc}") from exc

    content = response.choices[0].message.content
    if not content or not str(content).strip():
        raise LLMError("Empty LLM response")
    return str(content).strip()


def chat_json(
    *,
    system: str,
    user: str,
    temperature: float | None = None,
    max_tokens: int | None = None,
    client=None,
) -> str:
    """One chat completion that must return a JSON object string."""
    return _completion(
        system=system,
        user=user,
        max_tokens=max_tokens
        if max_tokens is not None
        else config.LLM_MAX_TOKENS_CLASSIFY,
        temperature=temperature,
        json_mode=True,
        client=client,
    )


def chat_text(
    *,
    system: str,
    user: str,
    temperature: float | None = None,
    max_tokens: int | None = None,
    client=None,
) -> str:
    """One chat completion for grounded answer drafting."""
    return _completion(
        system=system,
        user=user,
        max_tokens=max_tokens
        if max_tokens is not None
        else config.LLM_MAX_TOKENS_GENERATE,
        temperature=temperature,
        json_mode=False,
        client=client,
    )
