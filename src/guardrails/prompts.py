"""Prompt / policy strings — kept short for Groq 8K TPM / 200K TPD caps.

Classifier and generator prompts are intentionally compact. Citation URL and
last-updated footer are owned by the formatter, so the generator is told not
to emit them (saves tokens and stops invented links/dates).
"""

from __future__ import annotations

from src import config

# Full architecture §8.1 policy (docs / UI). Generator uses the shorter variant.
SYSTEM_POLICY = """You are a facts-only mutual fund FAQ assistant for selected HDFC schemes.
Answer only from provided context.
Never give investment advice or recommendations.
Never compare funds or compute returns.
Keep answers to at most 3 sentences.
Include exactly one source URL from context.
End with `Last updated from sources: <date>`.
If unsure or context missing, refuse to speculate."""

# Token-thrifty generator system prompt (no URL/date — formatter owns those).
GENERATOR_SYSTEM = (
    "Facts-only HDFC scheme FAQ. Use ONLY the Context. "
    "≤3 short sentences. No advice, comparisons, returns, URLs, or dates. "
    "No invented numbers. If Context lacks the fact, reply exactly: INSUFFICIENT."
)

DISCLAIMER = config.DISCLAIMER

INTENTS = ("factual", "advisory", "performance", "out_of_scope")
ATTRIBUTES = config.ATTRIBUTES


def classifier_system_prompt(scheme_ids: list[str]) -> str:
    """Compact closed-enum classifier prompt (JSON only)."""
    schemes = "|".join(scheme_ids)
    attrs = "|".join(ATTRIBUTES)
    intents = "|".join(INTENTS)
    return (
        "Classify HDFC MF FAQ questions. Reply JSON only:\n"
        '{"intent":"<i>","scheme_id":<id|null>,"attribute":<a|null>,"reason":"<short>"}\n'
        f"intent∈[{intents}]\n"
        f"scheme_id∈[{schemes}]|null\n"
        f"attribute∈[{attrs}]|null\n"
        "factual=scheme facts; advisory=advice/compare/should-I/better; "
        "performance=returns/CAGR/how-done; out_of_scope=other AMC/unrelated. "
        "Comparisons=advisory. Use attribute=null when multiple attributes of one scheme "
        "are asked, for other scheme facts (objective, tax, fund managers, stamp duty), "
        "or when unknown. No extra keys."
    )


def classifier_user_prompt(query: str) -> str:
    # Question only — system already has the schema.
    return query.strip()[: config.MAX_QUERY_CHARS]


def generator_system_prompt() -> str:
    return GENERATOR_SYSTEM


def generator_user_prompt(*, question: str, context: str) -> str:
    q = question.strip()[: config.MAX_QUERY_CHARS]
    return f"Context:\n{context.strip()}\n\nQ:\n{q}\n\nA:"


def stricter_generator_user_prompt(
    *, question: str, context: str, validator_reason: str
) -> str:
    q = question.strip()[: config.MAX_QUERY_CHARS]
    reason = validator_reason.strip()[:160]
    return (
        f"Context:\n{context.strip()}\n\nQ:\n{q}\n\n"
        f"Fix ({reason}). ≤3 sentences; copy numbers from Context only; "
        f"no advice/URLs/dates.\nA:"
    )
