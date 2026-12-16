"""Prometheus metric definitions for JAOT business metrics.

All metric names are prefixed with `jaot_` for namespace clarity.
These are global metrics only -- no per-organization labels to avoid cardinality explosion.
"""

from prometheus_client import REGISTRY, Counter, Gauge, Histogram, Info

from app.version import APP_VERSION

SOLVE_TOTAL = Counter(
    "jaot_solve_total",
    "Total optimization solve requests",
    labelnames=["status", "generator"],
)

SOLVE_DURATION = Histogram(
    "jaot_solve_duration_seconds",
    "Duration of solver execution in seconds",
    buckets=[0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120],
)

ACTIVE_SOLVES = Gauge(
    "jaot_active_solves",
    "Number of currently running solver instances",
    multiprocess_mode="livesum",
)

# Auto-routing observability (Phase 7.4 / D-13 / INT-01)
#
# SOLVER_AUTO_ROUTE_DECISIONS bounds cardinality with 2 closed-vocabulary
# labels: solver_used ∈ {scip, highs, hexaly} and reason ∈ {lp_routed_to_highs,
# quadratic_routed_to_hexaly, milp_routed_to_scip, hexaly_unavailable_fallback}.

SOLVER_AUTO_ROUTE_DECISIONS = Counter(
    "jaot_solver_auto_route_decisions_total",
    "Auto-routing decisions by effective solver and reason slug",
    labelnames=["solver_used", "reason"],
)

# Hexaly platform license expiry (Phase 7.4 / D-07 / HEX-09)
#
# Cardinality is bounded by a single label (license_fingerprint = sha256[:8]
# of the .lic plaintext). In production the series comes from
# HexalyLicenseCollector, on the one worker that mounts the licence.

HEXALY_LICENSE_DAYS_REMAINING = Gauge(
    "jaot_hexaly_platform_license_days_remaining",
    "Days until the platform Hexaly license expires (-1 if unknown/unparseable)",
    labelnames=["license_fingerprint"],
    multiprocess_mode="livemostrecent",
)

# LLM metrics
#
# Track upstream LLM failures separately from generic HTTP metrics so the
# admin can see "Anthropic is out of quota" at a glance in Grafana and
# Alertmanager can page on quota exhaustion without noise from unrelated
# 5xx traffic. Labels are bounded (provider ∈ {anthropic}, kind ∈ LLM_ERROR_KINDS,
# account ∈ LLM_ACCOUNTS) to keep cardinality tiny.

#: What ``classify_anthropic_error`` can answer.
LLM_ERROR_KINDS = (
    "quota_exhausted",
    "auth_failed",
    "not_configured",
    "rate_limit",
    "overloaded",
    "timeout",
    "connection",
    "api_error",
    "unexpected",
    "unknown",
)

#: Whose Anthropic account the call ran on. A refused key is the platform's problem
#: in the first case and the organization's own in the second.
LLM_ACCOUNTS = ("platform", "organization")

LLM_REQUESTS_TOTAL = Counter(
    "jaot_llm_requests_total",
    "Total LLM formulation requests",
    labelnames=["outcome"],  # success | error
)

LLM_UPSTREAM_ERRORS = Counter(
    "jaot_llm_upstream_errors_total",
    "LLM upstream provider errors categorized by kind",
    labelnames=["provider", "kind", "account"],
)

LLM_RETRIES_TOTAL = Counter(
    "jaot_llm_retries_total",
    "LLM auto-retries triggered by truncation or transient failures",
    labelnames=["reason"],  # truncation | chunked_fallback
)

# Contact form (Phase 9 / D-01 / D-04 / T-09-09)
#
# Bounded-cardinality labels:
#   CONTACT_SPAM_BLOCKED.reason ∈ {honeypot, rate_limit_minute, rate_limit_day, validation}
#   CONTACT_SEND_ATTEMPTS.result ∈ {sent, retry, failed}
# NO user-supplied values appear as labels — T-09-09 PII-redaction.

CONTACT_SPAM_BLOCKED = Counter(
    "jaot_contact_spam_blocked_total",
    "Contact-form submissions blocked by anti-spam guards (honeypot, rate-limit, validation).",
    labelnames=["reason"],
)

CONTACT_SEND_ATTEMPTS = Counter(
    "jaot_contact_message_send_attempts_total",
    "Attempts to deliver a contact_messages row via SMTP (Celery task).",
    labelnames=["result"],
)

# A labelled counter has no series until it is first used, and then it appears with
# the value 1. ``increase()`` needs two values, so it never saw the first event, and
# the alerts that fire on one event stayed silent: the Anthropic key was refused on
# 2026-12-03 and nobody heard. These start at 0.
for _kind in LLM_ERROR_KINDS:
    for _account in LLM_ACCOUNTS:
        LLM_UPSTREAM_ERRORS.labels(provider="anthropic", kind=_kind, account=_account)
for _reason in ("honeypot", "rate_limit_minute", "rate_limit_day", "validation"):
    CONTACT_SPAM_BLOCKED.labels(reason=_reason)
for _result in ("sent", "retry", "failed"):
    CONTACT_SEND_ATTEMPTS.labels(result=_result)


APP_INFO = Info(
    "jaot_app",
    "JAOT application information",
)


def init_app_info(version: str = APP_VERSION) -> None:
    """Initialize application info metric. Called once at startup."""
    APP_INFO.info({"version": version, "solver": "scip"})


#: Collector classes already registered on the default registry.
_REGISTERED_COLLECTORS: set[type] = set()


def register_collector_once(collector: object) -> None:
    """Register a scrape-time custom collector on the default registry, at most once.

    ``create_app()`` runs many times in the test suite, and a duplicate
    registration raises ValueError — so every collector needs this guard. It was
    written out twice (LLM budget, DB pool) before being pulled up here; the
    third would have made it three.

    Keyed on the collector's type rather than a per-module flag: one collector
    class contributes one set of series, so a second instance of the same class
    has nothing new to add. The ValueError is still caught, because another
    process-wide registration can beat us to the name.
    """
    if type(collector) in _REGISTERED_COLLECTORS:
        return
    try:
        REGISTRY.register(collector)  # type: ignore[arg-type]
    except ValueError:
        # Duplicated timeseries — something already registered these names.
        pass
    _REGISTERED_COLLECTORS.add(type(collector))
