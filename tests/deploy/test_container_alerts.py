"""The container alerts name every worker the production compose file starts.

`CeleryWorkerDown` listed three workers while production ran seven, so a stopped
CBC, GLPK, JAOS or comparison worker raised nothing. `promtool` checks what the
rules do (monitoring/prometheus/tests); this checks whom they watch.
"""

import re
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_COMPOSE = _ROOT / "deploy" / "docker-compose.prod.yml"
_RULES = _ROOT / "monitoring" / "prometheus" / "alert_rules.yml"


def _services() -> dict[str, dict]:
    return yaml.safe_load(_COMPOSE.read_text(encoding="utf-8"))["services"]


def _rule(name: str) -> dict:
    groups = yaml.safe_load(_RULES.read_text(encoding="utf-8"))["groups"]
    return next(r for g in groups for r in g["rules"] if r.get("alert") == name)


def _workers(*, opt_in: bool) -> set[str]:
    return {
        svc["container_name"]
        for key, svc in _services().items()
        if key.startswith("celery_worker_") and bool(svc.get("profiles")) is opt_in
    }


def test_worker_down_watches_every_worker_that_always_runs():
    expr = _rule("CeleryWorkerDown")["expr"]
    absent = set(re.findall(r'or absent\(container_last_seen\{name="([^"]+)"\}\)', expr))

    assert len(absent) >= 7
    assert absent == _workers(opt_in=False)


def test_worker_down_checks_the_age_of_every_worker():
    expr = _rule("CeleryWorkerDown")["expr"]
    pattern = re.search(r'name=~"(jaot_prod_celery_\([^"]+\))"', expr)

    assert pattern is not None
    always, opt_in = _workers(opt_in=False), _workers(opt_in=True)
    assert opt_in == {"jaot_prod_celery_hexaly"}
    assert all(re.fullmatch(pattern.group(1), name) for name in always | opt_in)


def test_every_container_the_alerts_name_exists():
    names = {svc["container_name"] for svc in _services().values() if "container_name" in svc}
    named = set(re.findall(r'\{name="(jaot_prod_[a-z_]+)"', _RULES.read_text(encoding="utf-8")))

    assert named
    assert named <= names


def test_cadvisor_can_reach_containerd():
    """Without this socket cAdvisor exports no container names on Docker 29."""
    volumes = _services()["cadvisor"]["volumes"]

    assert "/run/containerd/containerd.sock:/run/containerd/containerd.sock:ro" in volumes
