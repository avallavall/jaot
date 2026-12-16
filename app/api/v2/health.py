"""Health check and metrics endpoints for API v2."""

import asyncio
import logging
import platform
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import psutil
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from app.schemas.health import RecentRequestEntry, RecentRequestsResponse
from app.shared.core.metrics import metrics_collector
from app.shared.utils.bounded_probe import BoundedProbe
from app.shared.utils.ttl_probe import TTLProbe
from app.version import APP_VERSION

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])

# The health probes run on threads of their own, never on the AnyIO threadpool
# that carries ordinary requests (D-25).
#
# This is the second half of taking health out of the queue. Removing the DB
# dependency stopped the probe waiting for a *connection*, but the handlers are
# still synchronous work, and bounding the request threadpool to the pool size
# made the remaining competition worse, not better: where a probe used to be one
# of 40 tokens it would now be one of 10, so ten concurrent long solves could
# starve it outright — and a starved probe is a restarted container.
#
# Two workers: one for the probe in flight, one so a slow probe cannot block the
# next one. Nothing else is allowed to use this executor.
_HEALTH_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="jaot-health")

# How long a health answer waits for the database. A frozen one never answers, and two
# questions without an answer took both threads above: no more health checks until
# somebody restarted the container. Past this the database is reported as down.
_DATABASE_ANSWERS_WITHIN_SECONDS = 0.8
_database_probe: BoundedProbe[float] = BoundedProbe("jaot-health-database")
_maintenance_read: BoundedProbe[bool] = BoundedProbe("jaot-health-maintenance")

# Re-export the Hexaly worker probe from the domain-friendly module so the
# /health/status handler keeps a stable reference target. Extraction breaks
# the solver.services -> api.v2.health -> pyscipopt import-linter cycle.
from app.domains.solver.services.worker_health import _probe_hexaly_worker  # noqa: E402, F401

# MAINTENANCE_MODE TTL cache (D-7.1-13, E-13).
# Scope: /health handler only. DO NOT generalize into a cross-cutting PSS
# read-through cache (explicit anti-pattern per D-7.1-13).
#
# ``serve_stale``: the refresh spans a session checkout, so waiting on it means
# waiting out pool_timeout, and with a blocking acquire every caller would pay
# that in turn, serially. A caller that finds the refresh already running
# serves the stale value instead, which is what waiting would have given it.
#
# ``first_wait_seconds``: on the very first probe there IS no stale value and
# the fallback is a hard-coded False. A container starting inside a maintenance
# window sees a liveness probe, a metrics scrape and a user request arrive
# together: one wins the lock, the others reported maintenance OFF while it was
# on. 2 s is well under DB_POOL_TIMEOUT, so it can never be the slow part.
#
# ``cold_value=False``: reporting maintenance ON over a transient blip would
# take a healthy site down.
_MAINTENANCE_PROBE_CACHE_SECONDS = 10.0
_FIRST_PROBE_WAIT_SECONDS = 2.0
_maintenance_probe = TTLProbe[bool](
    ttl_seconds=_MAINTENANCE_PROBE_CACHE_SECONDS,
    on_contention="serve_stale",
    first_wait_seconds=_FIRST_PROBE_WAIT_SECONDS,
    cold_value=False,
)


def _read_maintenance_mode() -> bool:
    """Read MAINTENANCE_MODE once. Never raises.

    D-25: this owns its session instead of receiving one from
    ``Depends(get_db)``. FastAPI resolves dependencies *before* entering the
    handler, so the old signature checked out a pooled connection on **every**
    health request — including the ~9 out of 10 that the cache serves without
    touching the database at all. Under saturation that made the health check
    queue behind ordinary traffic, which is how a slow API became a restarting
    one.

    On failure it returns the last known value, so the cache is written either
    way: returning without writing would leave the TTL expired, and the next
    probe would immediately pay another full pool_timeout.
    """
    from app.services.platform_settings_service import PlatformSettingsService  # noqa: PLC0415
    from app.shared.db.session import SessionLocal  # noqa: PLC0415

    def read() -> bool:
        db = SessionLocal()
        try:
            return PlatformSettingsService.get_bool(db, "MAINTENANCE_MODE", default=False)
        finally:
            db.close()

    try:
        return _maintenance_read.ask(read, within=_DATABASE_ANSWERS_WITHIN_SECONDS)
    except Exception:  # noqa: BLE001 — infra probe must degrade, never raise
        last = _maintenance_probe.last_known
        return last if last is not None else False


def _probe_maintenance_mode() -> bool:
    """The maintenance flag, read at most once every 10 s per process.

    Sustained healthcheck load (a liveness probe every 10 s across N replicas)
    invokes ``PSS.get_bool`` at most once per window per process, not on every
    /health hit.
    """
    return _maintenance_probe.get(_read_maintenance_mode)


class SystemMetrics(BaseModel):
    """System resource metrics."""

    cpu_percent: float = Field(..., description="CPU usage percentage")
    memory_percent: float = Field(..., description="Memory usage percentage")
    memory_available_mb: float = Field(..., description="Available memory in MB")
    disk_usage_percent: float = Field(..., description="Disk usage percentage")


class HealthResponse(BaseModel):
    """Health check response with system metrics."""

    status: str
    version: str
    solver: str
    system: SystemMetrics
    uptime_seconds: float
    python_version: str
    maintenance: bool = False


class MetricsResponse(BaseModel):
    """Application metrics response."""

    uptime_seconds: float
    start_time: str
    total_requests: int
    total_successful: int
    total_failed: int
    problem_stats: dict[str, Any]


@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Check API health and readiness with system metrics.

    Returns detailed health information including:
    - Solver status
    - System resource usage (CPU, memory, disk)
    - Application uptime
    - Python version
    - Maintenance mode flag

    Takes no DB session and no request-threadpool token (D-25). The maintenance
    flag is read behind a 10s TTL cache that opens its own short-lived session,
    and the work that cache does not cover runs on the health executor — so a
    liveness answer never queues behind ordinary traffic, whether for a
    connection or for a thread.
    """
    return await asyncio.get_running_loop().run_in_executor(_HEALTH_EXECUTOR, _collect_health)


def _registered_solvers() -> str:
    """The solvers this process has registered, newest answer every call.

    This used to be the literal string "SCIP (universal)", written before the
    platform took a second solver. The admin panel showed it as the whole truth
    and named one of four. ``/health`` is public, so this stays a plain list of
    names: which of them is up right now, and what each can express, is behind
    ``GET /api/v2/solvers/available``.
    """
    # Imported here: importing the registry at module level puts pyscipopt on
    # the import path of a public health endpoint (see the note above).
    from app.domains.solver.adapters import registry  # noqa: PLC0415

    try:
        names = sorted(cap.name for cap in registry.list_available())
    except Exception:  # pragma: no cover - health must never fail on this
        logger.warning("Could not read the solver registry for /health", exc_info=True)
        return "unknown"
    return ", ".join(names) if names else "none registered"


def _collect_health() -> HealthResponse:
    """The blocking half of /health. Runs on the health executor."""
    # interval=None is REQUIRED here, not a preference: interval=0.1 sleeps 100ms
    # inside the call, and this handler runs on the event loop, so every health
    # check froze the whole worker for that long. This endpoint is the most-called
    # one in the system (the container health check polls it, and that traffic is
    # classified internal, hence exempt from the public rate limit).
    # interval=None reads the CPU delta since the previous call in this process
    # instead of sampling, which for a polled endpoint is the more meaningful
    # number anyway (average over the polling gap, not a 100ms snapshot).
    # The counter is primed at startup so the first request is not 0.0.
    cpu_percent = psutil.cpu_percent(interval=None)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    app_stats = metrics_collector.get_stats()

    is_maintenance = _probe_maintenance_mode()

    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        solver=_registered_solvers(),
        system=SystemMetrics(
            cpu_percent=round(cpu_percent, 2),
            memory_percent=round(memory.percent, 2),
            memory_available_mb=round(memory.available / (1024 * 1024), 2),
            disk_usage_percent=round(disk.percent, 2),
        ),
        uptime_seconds=round(app_stats.get("uptime_seconds", 0), 2),
        python_version=platform.python_version(),
        maintenance=is_maintenance,
    )


@router.get("/metrics", response_model=MetricsResponse)
def get_metrics() -> MetricsResponse:
    """Get application performance metrics."""
    stats = metrics_collector.get_stats()

    return MetricsResponse(
        uptime_seconds=round(stats["uptime_seconds"], 2),
        start_time=stats["start_time"],
        total_requests=stats["total_requests"],
        total_successful=stats["total_successful"],
        total_failed=stats["total_failed"],
        problem_stats=stats["problem_stats"],
    )


@router.get("/metrics/recent", response_model=RecentRequestsResponse)
def get_recent_requests(
    limit: int = Query(default=10, ge=1, le=100, description="Number of recent requests to return"),
) -> RecentRequestsResponse:
    """Get recent request history."""
    recent = metrics_collector.get_recent_requests(limit=limit)
    return RecentRequestsResponse(
        recent_requests=[RecentRequestEntry(**entry) for entry in recent],
        count=len(recent),
    )


class ComponentStatus(BaseModel):
    """Status of a single component."""

    name: str
    status: str  # "healthy", "degraded", "down"
    latency_ms: float | None = None
    message: str | None = None


class DetailedStatusResponse(BaseModel):
    """Detailed health status for SLA monitoring."""

    status: str  # "healthy", "degraded", "down"
    version: str
    uptime_seconds: float
    components: list[ComponentStatus]
    sla_target: str
    checks_passed: int
    checks_total: int


@router.get("/status", response_model=DetailedStatusResponse)
async def detailed_status() -> DetailedStatusResponse:
    """Detailed health status with component checks.

    Used for SLA monitoring and uptime tracking, and by the container health
    check. The checks themselves block — a SELECT, a SCIP solve, a Celery
    ping — so they run on the health executor rather than on the request
    threadpool: this probe must not compete for a thread with the very load it
    is reporting on.
    """
    return await asyncio.get_running_loop().run_in_executor(_HEALTH_EXECUTOR, _collect_status)


def _time_a_query() -> float:
    """Milliseconds the database takes to answer, connection included."""
    from app.shared.db.session import SessionLocal  # noqa: PLC0415

    t0 = time.monotonic()
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    finally:
        db.close()
    return round((time.monotonic() - t0) * 1000, 2)


def _collect_status() -> DetailedStatusResponse:
    """The blocking half of /health/status. Runs on the health executor.

    Takes no DB session from FastAPI (D-25). ``Depends(get_db)`` used to check
    out a pooled connection before the handler ran: when the pool was exhausted
    the probe blocked for
    the full ``pool_timeout`` and Docker's 10s timeout expired, marking a
    merely-slow container unhealthy and restarting it — which moved its load
    onto the remaining workers. Acquiring the connection *inside* the check
    turns pool exhaustion into what it actually is: a reported "database is
    down", answered promptly, instead of a restart cascade.
    """
    components = []
    app_stats = metrics_collector.get_stats()

    # 1. Database check — owns its session, so exhaustion is reported, not queued on.
    try:
        db_latency = _database_probe.ask(_time_a_query, within=_DATABASE_ANSWERS_WITHIN_SECONDS)
        components.append(
            ComponentStatus(
                name="database",
                status="healthy",
                latency_ms=db_latency,
            )
        )
    except TimeoutError:
        logger.error(
            "Health check: no answer from the database in %.1f s", _DATABASE_ANSWERS_WITHIN_SECONDS
        )
        components.append(
            ComponentStatus(
                name="database",
                status="down",
                message=f"no answer in {_DATABASE_ANSWERS_WITHIN_SECONDS:g} s",
            )
        )
    except SQLAlchemyTimeoutError as e:
        # Distinguish "no free connection" from "the database is unreachable":
        # they need different operator responses (raise the pool / bound
        # admission vs. go look at Postgres).
        logger.error("Health check: database pool exhausted: %s", e)
        components.append(
            ComponentStatus(
                name="database",
                status="down",
                message="connection pool exhausted (no free connection within pool_timeout)",
            )
        )
    except Exception as e:
        logger.error("Health check: database connectivity failed: %s", e)
        components.append(
            ComponentStatus(
                name="database",
                status="down",
                message=str(e)[:200],
            )
        )

    # 2. Solver check
    try:
        t0 = time.monotonic()
        from pyscipopt import Model

        m = Model("health_check")
        m.hideOutput()
        x = m.addVar("x", lb=0)
        m.setObjective(x, "minimize")
        m.addCons(x >= 1)
        m.optimize()
        solver_latency = round((time.monotonic() - t0) * 1000, 2)
        components.append(
            ComponentStatus(
                name="solver",
                status="healthy",
                latency_ms=solver_latency,
            )
        )
    except Exception as e:
        logger.error("Health check: solver availability failed: %s", e)
        components.append(
            ComponentStatus(
                name="solver",
                status="down",
                message=str(e)[:200],
            )
        )

    # 3. Hexaly worker availability (Phase 7 / D-21)
    #
    # Reports whether a Hexaly worker process in this deployment can serve
    # a solve: hexaly SDK importable (SDK present in this process/container)
    # AND Celery-ping responds on the dedicated ``solve_hexaly`` queue.
    # Intentionally does NOT query ``solver_licenses`` — /health is
    # infrastructure-only and must not depend on business data (D-21).
    #
    # When the API container itself does not carry the hexaly SDK (the usual
    # case — the SDK only ships in the ``jaot-worker-hexaly`` image),
    # ``sdk_importable`` is False and the status degrades to "down".
    # Operators running without the Hexaly worker see one degraded row;
    # operators running with it see a healthy row; nothing leaks about
    # per-org license state.
    try:
        from app.domains.solver.adapters.hexaly_availability import hexaly_available

        sdk_importable = hexaly_available()
    except Exception:  # noqa: BLE001 — defensive; any probe failure == unavailable
        sdk_importable = False

    hexaly_queue_ok = False
    hexaly_msg: str | None = None
    if sdk_importable:
        # inspect().active_queues() filtered for 'solve_hexaly' (naive ping()
        # would be answered by any SCIP / HiGHS worker on the broker too).
        # Short timeout + TTL cache keep a flapping broker from stalling us.
        hexaly_queue_ok, hexaly_msg = _probe_hexaly_worker()
    else:
        hexaly_msg = "Hexaly SDK not installed in this process"

    if hexaly_queue_ok and sdk_importable:
        hexaly_status = "healthy"
    else:
        # "degraded" rather than "down" — Hexaly is commercial/optional
        # and a JAOT deployment without it is still a valid configuration
        # (customers simply can't solve with solver_name="hexaly").
        hexaly_status = "degraded"
    components.append(
        ComponentStatus(
            name="solver_worker_hexaly",
            status=hexaly_status,
            message=hexaly_msg,
        )
    )

    # 4. Memory check (was #3 pre-Phase 7)
    memory = psutil.virtual_memory()
    mem_status = "healthy"
    mem_msg = None
    if memory.percent > 95:
        mem_status = "down"
        mem_msg = f"Memory usage critical: {memory.percent}%"
    elif memory.percent > 85:
        mem_status = "degraded"
        mem_msg = f"Memory usage high: {memory.percent}%"
    components.append(
        ComponentStatus(
            name="memory",
            status=mem_status,
            message=mem_msg,
        )
    )

    # 5. Disk check (was #4 pre-Phase 7)
    disk = psutil.disk_usage("/")
    disk_status = "healthy"
    disk_msg = None
    if disk.percent > 95:
        disk_status = "down"
        disk_msg = f"Disk usage critical: {disk.percent}%"
    elif disk.percent > 85:
        disk_status = "degraded"
        disk_msg = f"Disk usage high: {disk.percent}%"
    components.append(
        ComponentStatus(
            name="disk",
            status=disk_status,
            message=disk_msg,
        )
    )

    # Overall status
    statuses = [c.status for c in components]
    if "down" in statuses:
        overall = "down"
    elif "degraded" in statuses:
        overall = "degraded"
    else:
        overall = "healthy"

    healthy_count = sum(1 for s in statuses if s == "healthy")

    return DetailedStatusResponse(
        status=overall,
        version=APP_VERSION,
        uptime_seconds=round(app_stats.get("uptime_seconds", 0), 2),
        components=components,
        sla_target="99.9%",
        checks_passed=healthy_count,
        checks_total=len(components),
    )
