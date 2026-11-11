"""Move the AI assistant onto Claude Sonnet 5.5 / Opus 5.5.

Data-only migration, for the reason 20260725_llm_models_v5 gives: the models
live in ``platform_settings`` and the DB row wins over the registry default, so
editing the registry alone never reaches an existing install.

Changes (new <- old):
  - LLM_DEFAULT_MODEL:   claude-sonnet-5-5 <- claude-sonnet-5
  - LLM_ADVANCED_MODEL:  claude-opus-5-5   <- claude-opus-5
  - LLM_MODEL_PRICING_EUR_PER_MTOK: adds claude-sonnet-5-5 and claude-opus-5-5,
    and moves claude-sonnet-5 to its current list price. Anthropic kept the
    launch price of $2/$10 as the standard one; the $3/$15 this install stored
    never came into force.

The same two choices as the v5 migration:

- The model updates are **conditional on the old value**, so a model an
  operator pinned on purpose stays, and a re-run is a no-op.
- The pricing update **merges keys**. An entry is repriced only while it still
  holds the rate this install seeded, so a locally edited rate survives.

Revision ID: 20261111_llm_models_v5_5
Revises: 20260925_api_key_last4
Create Date: 2026-11-11
"""

import json

from alembic import op
from sqlalchemy import text

revision = "20261111_llm_models_v5_5"
down_revision = "20260925_api_key_last4"
branch_labels = None
depends_on = None

_UPDATED_BY = "llm_models_v5_5"

# (key, new_value, old_value) — applied only when the row still holds the
# other side of the pair.
_MODEL_CHANGES: list[tuple[str, str, str]] = [
    ("LLM_DEFAULT_MODEL", "claude-sonnet-5-5", "claude-sonnet-5"),
    ("LLM_ADVANCED_MODEL", "claude-opus-5-5", "claude-opus-5"),
]

_PRICING_KEY = "LLM_MODEL_PRICING_EUR_PER_MTOK"

# Anthropic USD list prices converted at ~1.08 USD/EUR, matching the registry.
_NEW_PRICES: dict[str, dict[str, float]] = {
    "claude-sonnet-5-5": {"input": 1.85, "output": 9.26},
    "claude-opus-5-5": {"input": 3.70, "output": 18.52},
}

# model -> (rate this install seeded, current list rate).
_REPRICED: dict[str, tuple[dict[str, float], dict[str, float]]] = {
    "claude-sonnet-5": (
        {"input": 2.78, "output": 13.89},
        {"input": 1.85, "output": 9.26},
    ),
}


def _swap_models(changes: list[tuple[str, str, str]]) -> None:
    """Apply (key, new, old) updates, but only where the row holds the old value."""
    conn = op.get_bind()
    for key, new_value, old_value in changes:
        conn.execute(
            text(
                "UPDATE platform_settings"
                " SET value = :new_value, updated_at = NOW(), updated_by = :updated_by"
                " WHERE key = :key AND value = :old_value"
            ),
            {
                "key": key,
                "new_value": new_value,
                "old_value": old_value,
                "updated_by": _UPDATED_BY,
            },
        )


def _merge_pricing(
    add: dict[str, dict[str, float]],
    remove: list[str],
    reprice: dict[str, tuple[dict[str, float], dict[str, float]]],
) -> None:
    """Add, remove and reprice entries without clobbering unrelated local edits.

    ``reprice`` maps a model to (expected, replacement): the entry changes only
    while it still equals ``expected``.
    """
    conn = op.get_bind()
    row = conn.execute(
        text("SELECT value FROM platform_settings WHERE key = :key"),
        {"key": _PRICING_KEY},
    ).first()
    if row is None:
        # Not seeded yet — the boot-time self-heal inserts the registry default,
        # which already carries these entries.
        return

    try:
        prices = json.loads(row[0])
    except (TypeError, ValueError):
        # Hand-edited into something unparseable: leave it alone rather than
        # destroying the operator's value.
        return
    if not isinstance(prices, dict):
        return

    changed = False
    for model, rates in add.items():
        if model not in prices:
            prices[model] = rates
            changed = True
    for model in remove:
        if prices.pop(model, None) is not None:
            changed = True
    for model, (expected, replacement) in reprice.items():
        if prices.get(model) == expected:
            prices[model] = replacement
            changed = True
    if not changed:
        return

    conn.execute(
        text(
            "UPDATE platform_settings"
            " SET value = :value, updated_at = NOW(), updated_by = :updated_by"
            " WHERE key = :key"
        ),
        {
            "key": _PRICING_KEY,
            "value": json.dumps(prices),
            "updated_by": _UPDATED_BY,
        },
    )


def upgrade() -> None:
    _swap_models(_MODEL_CHANGES)
    _merge_pricing(add=_NEW_PRICES, remove=[], reprice=_REPRICED)


def downgrade() -> None:
    # Mirror image: swap back only where the row still holds the new value.
    _swap_models([(key, old, new) for key, new, old in _MODEL_CHANGES])
    _merge_pricing(
        add={},
        remove=list(_NEW_PRICES),
        reprice={model: (new, old) for model, (old, new) in _REPRICED.items()},
    )
