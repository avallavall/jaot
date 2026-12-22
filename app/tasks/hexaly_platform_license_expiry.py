"""How many days the platform Hexaly licence has left, for Prometheus.

``HexalyLicenseCollector`` reads the .lic at each scrape, and the alert
``HexalyPlatformLicenseExpiringSoon`` reads the result. Only the Hexaly worker
mounts the licence, so only that worker reports it, and an instance without Hexaly
reports nothing. ``-1`` means the file is there and its expiry line cannot be parsed.

Not a task module: importing it registers the collector, and the Celery include list
is what makes the worker import it when it starts.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator

from prometheus_client.core import GaugeMetricFamily

from app.domains.solver.adapters._license_utils import (
    extract_expires_at,
    fingerprint,
)
from app.domains.solver.adapters.hexaly import HEXALY_LIC_PATH as LIC_PATH
from app.shared.core.metrics_exposition import add_to_shared_scrapes
from app.shared.utils.datetime_helpers import utcnow

logger = logging.getLogger(__name__)

# Sentinel value for "unknown" days remaining — Grafana shows as red bar,
# Alertmanager rule treats < 30 as warning so -1 also fires (intentional).
_UNKNOWN_DAYS_SENTINEL = -1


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


add_to_shared_scrapes(HexalyLicenseCollector())
