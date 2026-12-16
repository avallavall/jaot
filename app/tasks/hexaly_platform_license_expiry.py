"""How many days the platform Hexaly licence has left, for Prometheus.

Phase 7.4 / D-07 / HEX-09:
- ``HexalyLicenseCollector`` reads the .lic at each scrape. It is what the alert
  ``HexalyPlatformLicenseExpiringSoon`` sees in production. Only the Hexaly worker
  mounts the licence, so only that worker reports it, and an instance without
  Hexaly reports nothing.
- The daily Beat task does the same reading into ``HEXALY_LICENSE_DAYS_REMAINING``
  and logs it. It goes to the generic worker, which has no licence to read.
- ``-1`` means the file is there and its expiry line cannot be parsed.

Implementation split (mirrors ``app/tasks/license_tasks.py`` pattern):
- ``hexaly_platform_license_expiry_impl()``: pure function, no Celery context,
  no DB. Tests invoke directly (no Session needed because the task reads a
  filesystem path, not a DB row).
- ``hexaly_platform_license_expiry_sweep``: thin ``@celery_app.task`` wrapper
  that calls the impl + logs the summary.

Replaces the deleted ``app/tasks/license_tasks.py`` (Plan 09).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

from prometheus_client.core import GaugeMetricFamily

from app.domains.solver.adapters._license_utils import (
    extract_expires_at,
    fingerprint,
)
from app.domains.solver.adapters.hexaly import HEXALY_LIC_PATH as LIC_PATH
from app.shared.core.celery_app import celery_app
from app.shared.core.metrics_exposition import add_to_shared_scrapes
from app.shared.core.prometheus_metrics import HEXALY_LICENSE_DAYS_REMAINING
from app.shared.utils.datetime_helpers import utcnow

logger = logging.getLogger(__name__)

# Sentinel value for "unknown" days remaining — Grafana shows as red bar,
# Alertmanager rule treats < 30 as warning so -1 also fires (intentional).
_UNKNOWN_DAYS_SENTINEL = -1


def hexaly_platform_license_expiry_impl() -> dict[str, Any]:
    """Read ``LIC_PATH`` and update HEXALY_LICENSE_DAYS_REMAINING.

    Returns:
        Summary dict with keys:
          - ``days_remaining``: int — days until expiry, or ``-1`` when unknown
          - ``fingerprint``: str | None — sha256[:8] of the .lic plaintext, or
            ``None`` when the file is missing
    """
    # Reset gauge labels every run — operator-rotated licenses drop their
    # previous fingerprint to 0, preventing stale alerts from firing forever.
    try:
        HEXALY_LICENSE_DAYS_REMAINING.clear()
    except Exception as exc:  # pragma: no cover - prometheus_client is stable
        logger.warning("Could not clear HEXALY_LICENSE_DAYS_REMAINING: %s", exc)

    if not LIC_PATH.exists():
        # No series: "no licence here" is how every instance without Hexaly looks, and
        # a -1 would keep the alert firing on all of them.
        logger.info("hexaly_platform_license_expiry: %s not found", LIC_PATH)
        return {"days_remaining": _UNKNOWN_DAYS_SENTINEL, "fingerprint": None}

    plaintext_bytes = LIC_PATH.read_bytes()
    fp = fingerprint(plaintext_bytes)
    expires_at = extract_expires_at(plaintext_bytes)

    if expires_at is None:
        logger.warning(
            "hexaly_platform_license_expiry: could not parse expiry from %s "
            "(fingerprint=%s) — emitting -1 sentinel.",
            LIC_PATH,
            fp,
        )
        HEXALY_LICENSE_DAYS_REMAINING.labels(license_fingerprint=fp).set(_UNKNOWN_DAYS_SENTINEL)
        return {"days_remaining": _UNKNOWN_DAYS_SENTINEL, "fingerprint": fp}

    days_remaining = (expires_at - utcnow()).days
    HEXALY_LICENSE_DAYS_REMAINING.labels(license_fingerprint=fp).set(days_remaining)
    logger.info(
        "hexaly_platform_license_expiry: fingerprint=%s expires_at=%s days_remaining=%d",
        fp,
        expires_at.isoformat(),
        days_remaining,
    )
    return {"days_remaining": days_remaining, "fingerprint": fp}


class HexalyLicenseCollector:
    """Scrape-time reading of the licence this worker mounts, if it mounts one."""

    def collect(self) -> Iterator[GaugeMetricFamily]:
        try:
            if not LIC_PATH.exists():
                return
            plaintext = LIC_PATH.read_bytes()
        except OSError as exc:
            logger.warning("Could not read the Hexaly licence: %s", exc)
            return
        expires_at = extract_expires_at(plaintext)
        days = _UNKNOWN_DAYS_SENTINEL if expires_at is None else (expires_at - utcnow()).days
        gauge = GaugeMetricFamily(
            "jaot_hexaly_platform_license_days_remaining",
            "Days until the platform Hexaly license expires (-1 if unparseable)",
            labels=["license_fingerprint"],
        )
        gauge.add_metric([fingerprint(plaintext)], days)
        yield gauge


# The worker imports this module when it starts (the Celery include list).
add_to_shared_scrapes(HexalyLicenseCollector())


@celery_app.task(
    bind=True,
    name="hexaly_platform_license_expiry_sweep",
    acks_late=True,
)
def hexaly_platform_license_expiry_sweep(self: Any) -> dict[str, Any]:
    """Thin Celery wrapper — invokes the pure impl and returns the summary."""
    try:
        return hexaly_platform_license_expiry_impl()
    except Exception:
        logger.exception("hexaly_platform_license_expiry_sweep failed")
        raise


__all__ = [
    "LIC_PATH",
    "HexalyLicenseCollector",
    "hexaly_platform_license_expiry_impl",
    "hexaly_platform_license_expiry_sweep",
]
