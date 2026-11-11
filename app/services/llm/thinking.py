"""Thinking configuration for Anthropic requests.

Single place that decides how reasoning is requested, because getting it
wrong fails closed in three different ways:

- Manual extended thinking (``{"type": "enabled", "budget_tokens": N}``) is
  rejected with a 400 by every model from Opus 4.7 / Sonnet 5 onwards. The
  replacement is adaptive thinking plus an ``effort`` hint.
- From Sonnet 5 onwards, *omitting* the parameter no longer means "do not
  think" — the model thinks by default. Since ``max_tokens`` caps thinking
  and answer together, a request that used to fit now risks spending its
  budget on reasoning and truncating the JSON. The non-advanced path
  therefore asks for the least thinking the model allows instead of leaving
  the parameter unset.
- How "the least thinking" is spelled depends on the model. Sonnet 5.5 rejects
  ``{"type": "disabled"}`` with a 400 and takes ``{"type": "between_tools"}``,
  which no other model accepts. Opus 5.5 and the Fable / Mythos models cannot
  turn thinking off at all: effort is their only control. The model is
  admin-configurable, so the request is built from the model id it carries.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Effort levels the API accepts, cheapest first.
VALID_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

# API default. Also the fallback for an unrecognised setting value.
DEFAULT_EFFORT = "high"

# Effort sent with a thinking-off request to a model that always thinks.
MINIMUM_EFFORT = VALID_EFFORT_LEVELS[0]

# Reject "disabled"; their thinking-off form is "between_tools".
_BETWEEN_TOOLS_MODELS = frozenset({"claude-sonnet-5-5"})

# Reject "disabled" and have no thinking-off form.
_ALWAYS_THINKING_PREFIXES = ("claude-opus-5-5", "claude-fable-", "claude-mythos-")


def resolve_effort(db: Any | None = None) -> str:
    """Read LLM_THINKING_EFFORT, falling back to ``high`` if it is not valid.

    The setting is free-text (the registry has no enum type), so an admin
    typo would otherwise turn every advanced request into a 400.
    """
    from app.services.platform_settings_service import (
        PlatformSettingsService as PSS,
    )

    if db is not None:
        raw = PSS.get_str(db, "LLM_THINKING_EFFORT")
    else:
        from app.shared.db.session import SessionLocal

        _db = SessionLocal()
        try:
            raw = PSS.get_str(_db, "LLM_THINKING_EFFORT")
        finally:
            _db.close()

    effort = (raw or "").strip().lower()
    if effort in VALID_EFFORT_LEVELS:
        return effort

    logger.warning(
        "LLM_THINKING_EFFORT=%r is not one of %s — using %r",
        raw,
        ", ".join(VALID_EFFORT_LEVELS),
        DEFAULT_EFFORT,
        extra={"event_code": "llm.invalid_effort"},
    )
    return DEFAULT_EFFORT


def apply_thinking(
    kwargs: dict[str, Any],
    *,
    thinking: bool,
    db: Any | None = None,
) -> None:
    """Set the thinking (and effort) request fields on *kwargs* in place.

    Args:
        kwargs: Anthropic request kwargs, mutated in place. Its ``model``
            decides how thinking-off is spelled. An existing
            ``output_config`` (e.g. a structured-output ``format``) is
            extended rather than replaced.
        thinking: True for the advanced model — adaptive thinking at the
            configured effort. False for the default model — the least
            thinking the model allows.
        db: Optional DB session for runtime settings.
    """
    if thinking:
        kwargs["thinking"] = {"type": "adaptive"}
        kwargs.setdefault("output_config", {})["effort"] = resolve_effort(db)
        return

    model = str(kwargs.get("model") or "")
    if model in _BETWEEN_TOOLS_MODELS:
        kwargs["thinking"] = {"type": "between_tools"}
    elif model.startswith(_ALWAYS_THINKING_PREFIXES):
        kwargs["thinking"] = {"type": "adaptive"}
        kwargs.setdefault("output_config", {})["effort"] = MINIMUM_EFFORT
    else:
        kwargs["thinking"] = {"type": "disabled"}
