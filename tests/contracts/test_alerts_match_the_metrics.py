"""Every alert on the application's metrics can fire.

# CONTRACT-TEST: a rule names metrics, labels and label values that the application
# exports, and a latency its histogram can tell.

A rule on a label that does not exist is valid and silent. On 2026-12-16 the rules on
5xx, 401 and 429 filtered by ``status`` a metric that has no such label, the one on
latency asked for 5 seconds from a histogram that ended at 1, and the ones on contact
emails and the Hexaly licence read counters that only the workers had. On the 15th the
API answered hundreds of errors and nobody was told.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.domains.solver.adapters import _license_utils
from app.main import create_app
from app.shared.core.prometheus_metrics import LLM_ACCOUNTS, LLM_ERROR_KINDS
from app.tasks import hexaly_platform_license_expiry

_MONITORING = Path(__file__).resolve().parents[2] / "monitoring"

#: The application's own metrics: not a container name between quotes, nor a recorded
#: rule (``jaot:...``). ``jaot_backup_*`` is written by deploy/backup.sh.
_SELECTOR = re.compile(r"(?<![\w:\"])((?:jaot|http)_(?!backup_)[a-z0-9_]+)\s*(?:\{([^}]*)\})?")
_MATCHER = re.compile(r'([a-z_]+)\s*(=~|!~|!=|=)\s*"((?:[^"\\]|\\.)*)"')

#: Labels Prometheus adds to what it scrapes.
_ADDED_BY_PROMETHEUS = {"job", "instance", "service", "profile"}

#: Labels whose values are fixed, so a rule on another value can never match.
_VOCABULARY = {"kind", "account", "provider", "result", "reason"}


def _without_by_clauses(expression: str) -> str:
    return re.sub(r"\b(by|on|ignoring|without)\s*\([^)]*\)", "", expression)


def _expressions() -> Iterator[tuple[str, str]]:
    rules = yaml.safe_load((_MONITORING / "prometheus/alert_rules.yml").read_text("utf-8"))
    for group in rules["groups"]:
        for rule in group["rules"]:
            yield rule.get("alert") or rule["record"], rule["expr"]
    for dashboard in (_MONITORING / "grafana/dashboards").glob("*.json"):
        for panel in json.loads(dashboard.read_text("utf-8"))["panels"]:
            for target in panel.get("targets", []):
                yield f"panel {panel['title']}", target["expr"]


def _selectors() -> list[tuple[str, str, list[tuple[str, str, str]]]]:
    found = []
    for name, expression in _expressions():
        for metric, labels in _SELECTOR.findall(_without_by_clauses(expression)):
            found.append((name, metric, _MATCHER.findall(labels)))
    return found


@pytest.fixture(scope="module")
def exported() -> dict[str, list[dict[str, str]]]:
    """Sample name -> the label sets the application exports for it."""
    from app.shared.core.prometheus_metrics import SOLVE_TOTAL, init_app_info

    init_app_info()
    SOLVE_TOTAL.labels(status="optimal", generator="async")
    client = TestClient(create_app())
    client.get("/api/v2/health/status")
    client.get("/api/v2/projects")  # 401

    samples: dict[str, list[dict[str, str]]] = {}
    for family in text_string_to_metric_families(client.get("/metrics").text):
        for sample in family.samples:
            samples.setdefault(sample.name, []).append(sample.labels)
    # Reported by the worker that mounts the licence.
    samples["jaot_hexaly_platform_license_days_remaining"] = [{"license_fingerprint": "0"}]
    return samples


def test_there_is_something_to_check() -> None:
    names = {name for name, _, _ in _selectors()}

    assert {"HighApiErrorRate", "HighLoginFailureRate", "HighRateLimitHitRate"} <= names
    assert {"AnthropicAuthFailed", "ContactFormDeliveryFailing", "ApiDbPoolSaturated"} <= names


@pytest.mark.parametrize(
    ("rule", "metric", "matchers"),
    [pytest.param(*selector, id=f"{selector[0]}-{i}") for i, selector in enumerate(_selectors())],
)
def test_the_rule_reads_something_that_exists(
    exported: dict[str, list[dict[str, str]]],
    rule: str,
    metric: str,
    matchers: list[tuple[str, str, str]],
) -> None:
    assert metric in exported, f"{rule}: the application exports no {metric}"
    labels = set().union(*exported[metric])
    for label, operator, value in matchers:
        if label in _ADDED_BY_PROMETHEUS:
            continue
        assert label in labels, f"{rule}: {metric} has no label {label!r}, only {sorted(labels)}"
        if label not in _VOCABULARY and label != "le":
            continue
        values = {sample[label] for sample in exported[metric]}
        wanted = value.split("|") if operator in ("=~", "!~") else [value]
        missing = set(wanted) - values
        assert not missing, f"{rule}: {metric} never has {label}={sorted(missing)}"


def test_the_latency_the_alert_asks_for_is_inside_the_histogram(
    exported: dict[str, list[dict[str, str]]],
) -> None:
    """``histogram_quantile`` never answers more than the last finite bucket."""
    expression = next(e for name, e in _expressions() if name == "HighApiLatencyP99")
    asked = [float(s) for s in re.findall(r"histogram_quantile\(.*\) > ([\d.]+)", expression)]
    bounds = {sample["le"] for sample in exported["http_request_duration_seconds_bucket"]}

    assert asked
    assert max(float(bound) for bound in bounds - {"+Inf"}) > max(asked)
    assert set(re.findall(r'le="([^"]+)"', expression)) <= bounds


def test_the_first_event_is_an_increase(exported: dict[str, list[dict[str, str]]]) -> None:
    """A counter that appears with the value 1 has not increased, for Prometheus.

    The alerts that fire on one event need the 0 before it.
    """
    errors = exported["jaot_llm_upstream_errors_total"]

    assert {(s["kind"], s["account"]) for s in errors} == {
        (kind, account) for kind in LLM_ERROR_KINDS for account in LLM_ACCOUNTS
    }
    attempts = exported["jaot_contact_message_send_attempts_total"]
    assert {s["result"] for s in attempts} == {"sent", "retry", "failed"}


class TestHexalyLicence:
    """The worker that mounts the licence reports it; the others report nothing."""

    @pytest.fixture
    def licence(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        path = tmp_path / "hexaly.lic"
        monkeypatch.setattr(hexaly_platform_license_expiry, "LIC_PATH", path)
        return path

    def _samples(self) -> list[tuple[dict[str, str], float]]:
        collector = hexaly_platform_license_expiry.HexalyLicenseCollector()
        return [(s.labels, s.value) for family in collector.collect() for s in family.samples]

    def test_days_left_and_fingerprint(self, licence: Path) -> None:
        licence.write_text("EXPIRES=2099-12-31\n")

        ((labels, days),) = self._samples()

        assert labels == {"license_fingerprint": _license_utils.fingerprint(licence.read_bytes())}
        assert days > 20_000

    def test_a_renewed_licence_replaces_the_old_one(self, licence: Path) -> None:
        licence.write_text("EXPIRES=2000-01-01\n")
        ((_, expired),) = self._samples()
        licence.write_text("EXPIRES=2099-12-31\n")

        ((_, renewed),) = self._samples()

        assert expired < 0 < renewed

    def test_an_expiry_nobody_can_read_is_minus_one(self, licence: Path) -> None:
        licence.write_text("opaque\n")

        ((_, days),) = self._samples()

        assert days == -1

    def test_no_licence_is_no_series(self, licence: Path) -> None:
        assert self._samples() == []

    def test_the_daily_task_does_not_invent_one(self, licence: Path) -> None:
        """It reported -1 wherever there is no Hexaly, which is an alert for ever."""
        gauge = hexaly_platform_license_expiry.HEXALY_LICENSE_DAYS_REMAINING

        result = hexaly_platform_license_expiry.hexaly_platform_license_expiry_impl()

        assert result == {"days_remaining": -1, "fingerprint": None}
        assert [s for family in gauge.collect() for s in family.samples] == []
