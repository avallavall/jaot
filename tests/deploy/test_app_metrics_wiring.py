"""Prometheus reaches every process that counts something.

The workers had counters for solves and contact emails and no port, so two alerts
read metrics that never arrived. Adding a worker to the compose file has to add it
here too.
"""

from pathlib import Path

import yaml

from app.shared.core.metrics_exposition import WORKER_METRICS_PORT

_ROOT = Path(__file__).resolve().parents[2]


def _services() -> dict[str, dict]:
    text = (_ROOT / "deploy" / "docker-compose.prod.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)["services"]


def _job(name: str) -> dict:
    text = (_ROOT / "monitoring" / "prometheus" / "prometheus.yml").read_text(encoding="utf-8")
    return next(j for j in yaml.safe_load(text)["scrape_configs"] if j["job_name"] == name)


def _workers(*, opt_in: bool) -> set[str]:
    return {
        name
        for name, service in _services().items()
        if name.startswith("celery_worker_") and bool(service.get("profiles")) is opt_in
    }


def test_every_worker_is_scraped():
    job = _job("jaot-workers")
    fixed = {target for group in job["static_configs"] for target in group["targets"]}
    looked_up = {name for group in job["dns_sd_configs"] for name in group["names"]}

    assert len(fixed) >= 7
    assert fixed == {f"{name}:{WORKER_METRICS_PORT}" for name in _workers(opt_in=False)}
    assert looked_up == _workers(opt_in=True)
    assert {group["port"] for group in job["dns_sd_configs"]} == {WORKER_METRICS_PORT}


def test_every_process_that_counts_shares_its_numbers():
    services = _services()
    counting = {"api"} | _workers(opt_in=False) | _workers(opt_in=True)

    for name in counting:
        environment = dict(line.split("=", 1) for line in services[name]["environment"])
        directory = environment.get("PROMETHEUS_MULTIPROC_DIR")
        assert directory, name
        # The containers are read-only and run as the user 1001.
        mount = next((m for m in services[name]["tmpfs"] if m.startswith(f"{directory}:")), None)
        assert mount is not None, name
        assert "uid=1001" in mount, name


def test_prometheus_shares_a_network_with_the_workers():
    services = _services()

    for name in _workers(opt_in=False) | _workers(opt_in=True):
        assert set(services[name]["networks"]) & set(services["prometheus"]["networks"]), name
