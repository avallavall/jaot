"""One answer on /metrics, whichever process takes the scrape.

# CONTRACT-TEST: the numbers of every process are added up, and two scrapes in a row
# agree.

Production runs four API processes behind one port. Each answered with its own
counters (54, 134, 134, 33 in four scrapes a second apart, 2026-12-16), so every
alert built on a ``rate()`` of them was noise.

These tests start real processes: the mode is chosen when prometheus_client is
imported, so it cannot be switched on inside the test run.
"""

import os
import re
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import psutil
import pytest

_ROOT = Path(__file__).resolve().parents[2]


def _environment(directory: Path) -> dict[str, str]:
    return {
        **os.environ,
        "PROMETHEUS_MULTIPROC_DIR": str(directory),
        "PYTHONPATH": str(_ROOT),
    }


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="module")
def four_processes(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    port = _free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests._helpers.metrics_app:app"]
        + ["--port", str(port), "--workers", "4", "--log-level", "warning"],
        cwd=_ROOT,
        env=_environment(tmp_path_factory.mktemp("metrics")),
    )
    base = f"http://127.0.0.1:{port}"
    try:
        pids: set[int] = set()
        deadline = time.monotonic() + 90
        while len(pids) < 4:
            assert time.monotonic() < deadline, f"only {len(pids)} processes answered"
            try:
                pids.add(_get(f"{base}/work").json()["pid"])
            except httpx.TransportError:
                time.sleep(0.2)
        yield base
    finally:
        server.send_signal(signal.SIGTERM)
        server.wait(timeout=30)


def _get(url: str) -> httpx.Response:
    # A new connection each time, or the same process answers them all.
    return httpx.get(url, headers={"Connection": "close"}, timeout=10)


def _value(text: str, series: str) -> float | None:
    found = re.search(rf"^{re.escape(series)} (\S+)$", text, re.MULTILINE)
    return float(found.group(1)) if found else None


def _scrape(base: str) -> str:
    response = _get(f"{base}/metrics")
    assert response.status_code == 200
    return response.text


WORK = 'http_requests_total{handler="/work",method="GET",status="200"}'


def test_every_scrape_counts_the_requests_of_every_process(four_processes: str) -> None:
    before = _value(_scrape(four_processes), WORK)
    assert before is not None
    for _ in range(60):
        _get(f"{four_processes}/work")

    seen = {_value(_scrape(four_processes), WORK) for _ in range(12)}

    assert seen == {before + 60}


def test_errors_are_counted_by_status(four_processes: str) -> None:
    for _ in range(5):
        _get(f"{four_processes}/fail")

    text = _scrape(four_processes)

    assert _value(text, 'http_requests_total{handler="/fail",method="GET",status="503"}') == 5


def test_the_version_survives_the_merge(four_processes: str) -> None:
    """prometheus_client leaves Info metrics out of a shared scrape."""
    assert re.search(r"^jaot_app_info\{.*version=", _scrape(four_processes), re.MULTILINE)


def test_a_killed_process_leaves_no_request_in_progress(four_processes: str) -> None:
    """Its counters stay: those requests did happen. Its gauges do not."""
    gauge = 'http_requests_inprogress{handler="/hold",method="GET"}'
    _get(f"{four_processes}/work")
    with pytest.raises(httpx.TimeoutException):
        httpx.get(f"{four_processes}/hold", timeout=0.5)
    before = _scrape(four_processes)
    # The client gave up and the server is still at it.
    assert _value(before, gauge) == 1

    workers = _workers()
    assert len(workers) == 4
    for worker in workers:
        worker.kill()
    psutil.wait_procs(workers, timeout=10)

    after = _scrape_when_back(four_processes)
    assert not _value(after, gauge)
    assert _value(after, WORK) == _value(before, WORK)


def _workers() -> list[psutil.Process]:
    """The processes uvicorn started, which are grandchildren of this one."""
    return [
        process
        for process in psutil.Process().children(recursive=True)
        if "multiprocessing.spawn" in " ".join(process.cmdline())
    ]


def _scrape_when_back(base: str) -> str:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            return _scrape(base)
        except httpx.TransportError:
            time.sleep(0.2)
    raise AssertionError("the processes did not come back")


_WORKER = """
import os, sys, urllib.request
from app.shared.core import metrics_exposition as m
from app.shared.core.prometheus_metrics import CONTACT_SEND_ATTEMPTS, SOLVE_TOTAL

m.WORKER_METRICS_PORT = int(sys.argv[1])
children = []
for _ in range(2):
    pid = os.fork()
    if pid == 0:
        CONTACT_SEND_ATTEMPTS.labels(result="failed").inc()
        SOLVE_TOTAL.labels(status="optimal", generator="async").inc()
        os._exit(0)
    children.append(pid)
for pid in children:
    os.waitpid(pid, 0)
m.start_worker_metrics_server()
m.start_worker_metrics_server()  # Celery says "ready" again after losing the broker.
print(urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/metrics").read().decode())
"""


def test_a_worker_serves_what_its_children_counted(tmp_path: Path) -> None:
    """A Celery worker runs its tasks in forked children, which no port reaches."""
    done = subprocess.run(
        [sys.executable, "-c", _WORKER, str(_free_port())],
        cwd=_ROOT,
        env=_environment(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert done.returncode == 0, done.stderr
    assert _value(done.stdout, 'jaot_contact_message_send_attempts_total{result="failed"}') == 2
    assert _value(done.stdout, 'jaot_solve_total{generator="async",status="optimal"}') == 2
    # The version is the API's to tell. A worker served it empty.
    assert "jaot_app_info" not in done.stdout


def test_the_worker_health_check_leaves_no_files(tmp_path: Path) -> None:
    """``celery inspect ping`` runs every 30 seconds in each worker container.

    It imports the Celery app with the same environment. If that created the metric
    files of one more process each time, the 32 MB directory would fill in hours.
    """
    subprocess.run(
        [sys.executable, "-m", "celery", "-A", "app.shared.core.celery_app", "--help"],
        cwd=_ROOT,
        env=_environment(tmp_path),
        capture_output=True,
        timeout=120,
        check=True,
    )

    assert list(tmp_path.iterdir()) == []
