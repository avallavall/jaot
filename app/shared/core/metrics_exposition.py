"""One answer on /metrics for all the processes that count.

The API runs several processes behind one port and a Celery worker runs several
behind none. Each process used to keep its own counters: a scrape of the API read
whichever process took the request, and the workers' numbers were read by nobody.
Two scrapes in a row differed by thousands, so no ``rate()`` or ``increase()``
meant anything.

With ``PROMETHEUS_MULTIPROC_DIR`` set, prometheus_client keeps the numbers of each
process in files in that directory, and a scrape adds them up. The production
compose file sets it, on a tmpfs, for the API and for every worker. Without it
(development, tests) there is one process and its own registry answers.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

import psutil
from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Gauge,
    generate_latest,
    start_http_server,
)
from prometheus_client.core import Metric
from prometheus_client.multiprocess import MultiProcessCollector
from prometheus_client.registry import Collector
from prometheus_fastapi_instrumentator import Instrumentator

from app.shared.core.prometheus_metrics import APP_INFO

logger = logging.getLogger(__name__)

#: Where each Celery worker answers /metrics. Only the Docker network reaches it.
WORKER_METRICS_PORT = 8002

#: The upper bounds, in seconds, of the per-route latency histogram. An alert can
#: only ask about a latency below the last one: the default stops at 1 second, and
#: the rule for "P99 above 5 seconds" could never be true.
LATENCY_BUCKETS = (0.1, 0.5, 1, 2.5, 5, 10, 30, 60)

#: Collectors that answer the same in any process, so whichever takes the scrape
#: speaks for all.
_SAME_IN_EVERY_PROCESS: list[Collector] = []


def is_shared() -> bool:
    """Whether several processes share their numbers. prometheus_client reads the
    same variable, once, when it is imported."""
    return "PROMETHEUS_MULTIPROC_DIR" in os.environ


def add_to_shared_scrapes(collector: Collector) -> None:
    """Also serve a collector that answers the same in any process."""
    if collector not in _SAME_IN_EVERY_PROCESS:
        _SAME_IN_EVERY_PROCESS.append(collector)


class _AllProcesses(MultiProcessCollector):
    """The numbers of every process, without the gauges of the ones that died.

    Counters outlive their process, which is right: the requests did happen. A
    "requests in progress" does not: a process the kernel killed never took its own
    back, and it would count for ever.
    """

    def collect(self) -> Iterable[Metric]:
        for path in Path(self._path).glob("gauge_live*_*.db"):
            if not psutil.pid_exists(int(path.stem.rsplit("_", 1)[1])):
                path.unlink(missing_ok=True)
        return super().collect()


def scrape_registry() -> CollectorRegistry:
    """The registry a scrape reads."""
    if not is_shared():
        return REGISTRY
    registry = CollectorRegistry()
    _AllProcesses(registry)
    for collector in _SAME_IN_EVERY_PROCESS:
        registry.register(collector)
    return registry


def instrument_http(app: FastAPI) -> None:
    """Count the requests of the application and serve /metrics."""
    _forget_previous_application()
    # prometheus_client leaves Info metrics out of the shared files.
    add_to_shared_scrapes(APP_INFO)
    Instrumentator(
        should_group_status_codes=False,
        should_ignore_untemplated=True,
        excluded_handlers=["/metrics", ".*docs.*", ".*redoc.*", ".*openapi.*"],
        should_instrument_requests_inprogress=True,
        inprogress_name="http_requests_inprogress",
        inprogress_labels=True,
        # An AI answer streams for a minute on purpose. What can be slow is its start.
        should_exclude_streaming_duration=True,
    ).instrument(app, latency_lowr_buckets=LATENCY_BUCKETS)

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        # Not in the request threads: when they are all busy is when these numbers
        # matter most.
        body = await asyncio.to_thread(lambda: generate_latest(scrape_registry()))
        return Response(content=body, media_type=CONTENT_TYPE_LATEST)


def _forget_previous_application() -> None:
    """Drop the http_* metrics of an earlier ``create_app()`` in this process."""
    previous = {
        collector
        for name, collector in list(REGISTRY._names_to_collectors.items())
        if name.startswith("http_")
    }
    for collector in previous:
        try:
            REGISTRY.unregister(collector)
        except KeyError:
            logger.debug("A previous http_* metric was already gone", exc_info=True)


class SharedGauges:
    """Writes what a collector reports to the shared files, on a timer.

    A collector computes its values when asked, in the process that is asked. With
    several processes that leaves out what each of the others has of its own, such as
    its connection pool. It also makes a scrape wait for whatever the collector needs:
    with the pool full, the one that reads the AI budget held it for 5 seconds.

    ``mode`` is the ``multiprocess_mode`` of a prometheus_client gauge.
    """

    def __init__(self, collector: Collector, *, mode: str, seconds: float) -> None:
        self._collector = collector
        self._mode = mode
        self._seconds = seconds
        self._gauges: dict[str, Gauge] = {}

    def publish(self) -> None:
        for family in self._collector.collect():
            gauge = self._gauges.get(family.name)
            if gauge is None:
                gauge = self._gauges[family.name] = Gauge(
                    family.name,
                    family.documentation,
                    registry=None,
                    multiprocess_mode=self._mode,  # type: ignore[arg-type]
                )
            gauge.set(family.samples[0].value)

    def run(self, stop: threading.Event) -> None:
        while True:
            try:
                self.publish()
            except Exception:
                logger.warning("Could not publish %s", type(self._collector), exc_info=True)
            if stop.wait(self._seconds):
                return


def start_shared_gauges(*gauges: SharedGauges) -> Callable[[], None]:
    """Publish this process's gauges from now on. Returns how to stop.

    With one process there is nothing to share: the collectors answer the scrape.
    """
    stop = threading.Event()
    if is_shared():
        for each in gauges:
            threading.Thread(
                target=each.run, args=(stop,), name="shared-gauges", daemon=True
            ).start()
    return stop.set


_worker_server_started = False


def start_worker_metrics_server() -> None:
    """Serve the numbers of this Celery worker and of its child processes.

    Runs in the worker's main process. Celery says "ready" again after it loses the
    broker, so a second call does nothing. A worker that cannot serve its numbers
    still works: Prometheus reports the missing target (``WorkerMetricsDown``).
    """
    global _worker_server_started
    if _worker_server_started or not is_shared():
        return
    try:
        start_http_server(WORKER_METRICS_PORT, registry=scrape_registry())
    except OSError:
        logger.error("Could not serve metrics on port %d", WORKER_METRICS_PORT, exc_info=True)
        return
    _worker_server_started = True
    logger.info("Serving metrics on port %d", WORKER_METRICS_PORT)
