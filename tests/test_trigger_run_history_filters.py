"""A trigger's run history names the solver and the objective, and can be narrowed.

# CONTRACT-TEST: each run carries the solver and objective of the execution it
# produced (org-scoped); the solver filter, the search and the sort accept only
# fixed values (anything else is a 422) and keep pagination correct.

The history showed status, duration and time. With five solvers it could not say
which solver a run used or what it found, and it had one fixed order (QA,
2026-09-25).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import ModelExecution
from app.models.trigger import TriggerRun
from app.shared.utils.datetime_helpers import utcnow
from tests.test_triggers import _create_doc, _create_trigger, _create_version


def _execution(db: Session, org_id: str, exec_id: str, **fields) -> None:
    db.add(
        ModelExecution(
            id=exec_id,
            organization_id=org_id,
            status=fields.pop("status", "completed"),
            input_data={},
            origin="triggered",
            **fields,
        )
    )


def _run(
    db: Session,
    trigger,
    run_id: str,
    minutes_ago: int,
    *,
    execution_id: str | None = None,
    execution_time_ms: int | None = None,
    status: str = "completed",
) -> None:
    db.add(
        TriggerRun(
            id=run_id,
            trigger_id=trigger.id,
            organization_id=trigger.organization_id,
            status=status,
            execution_id=execution_id,
            execution_time_ms=execution_time_ms,
            webhook_attempts=0,
            created_at=utcnow() - timedelta(minutes=minutes_ago),
        )
    )


@pytest.fixture
def trigger_with_runs(db_session: Session, test_organization, test_user):
    """Four runs: two on JAOS, one on HiGHS, one refused before it solved."""
    doc = _create_doc(db_session, test_organization, test_user)
    version = _create_version(db_session, doc)
    trigger, _ = _create_trigger(db_session, test_organization, test_user, doc, version)
    org = test_organization.id

    _execution(db_session, org, "exe_run_a", solver_name="jaos", objective_value=12.0)
    _execution(db_session, org, "exe_run_b", solver_name="highs", objective_value=30.0)
    _execution(
        db_session, org, "exe_run_c", solver_name="jaos", objective_value=None, status="failed"
    )
    _run(db_session, trigger, "trun_a", 4, execution_id="exe_run_a", execution_time_ms=200)
    _run(db_session, trigger, "trun_b", 3, execution_id="exe_run_b", execution_time_ms=900)
    _run(
        db_session,
        trigger,
        "trun_c",
        2,
        execution_id="exe_run_c",
        execution_time_ms=50,
        status="failed",
    )
    _run(db_session, trigger, "trun_refused", 1, status="validation_failed")
    db_session.commit()
    return trigger


def _url(trigger) -> str:
    return f"/api/v2/triggers/{trigger.id}/runs"


def _ids(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()["items"]]


def test_each_run_names_its_solver_and_objective(authenticated_client, trigger_with_runs):
    rows = {
        row["id"]: row for row in authenticated_client.get(_url(trigger_with_runs)).json()["items"]
    }

    assert (rows["trun_a"]["solver_name"], rows["trun_a"]["objective_value"]) == ("jaos", 12.0)
    assert (rows["trun_b"]["solver_name"], rows["trun_b"]["objective_value"]) == ("highs", 30.0)
    # A run refused before it solved has no execution, and says nothing.
    assert rows["trun_refused"]["solver_name"] is None
    assert rows["trun_refused"]["objective_value"] is None


def test_a_single_run_names_its_solver_too(authenticated_client, trigger_with_runs):
    body = authenticated_client.get(f"{_url(trigger_with_runs)}/trun_b").json()
    assert (body["solver_name"], body["objective_value"]) == ("highs", 30.0)


# CONTRACT-TEST: a run's execution is looked up inside the caller's organization.
# A run row pointing at another organization's execution must not surface it.
def test_an_execution_of_another_organization_is_never_read(
    authenticated_client, db_session: Session, trigger_with_runs, test_organization_2
):
    _execution(
        db_session, test_organization_2.id, "exe_foreign", solver_name="scip", objective_value=99.0
    )
    _run(db_session, trigger_with_runs, "trun_foreign", 0, execution_id="exe_foreign")
    db_session.commit()

    rows = {
        row["id"]: row for row in authenticated_client.get(_url(trigger_with_runs)).json()["items"]
    }
    assert rows["trun_foreign"]["solver_name"] is None
    assert rows["trun_foreign"]["objective_value"] is None
    single = authenticated_client.get(f"{_url(trigger_with_runs)}/trun_foreign").json()
    assert single["solver_name"] is None


def test_the_solver_filter_lists_only_that_solvers_runs(authenticated_client, trigger_with_runs):
    response = authenticated_client.get(_url(trigger_with_runs), params={"solver": "jaos"})
    assert _ids(response) == ["trun_c", "trun_a"]
    assert response.json()["total"] == 2


@pytest.mark.parametrize("bad", ["auto", "Jaos", "cplex"])
def test_an_unknown_solver_is_refused(authenticated_client, trigger_with_runs, bad):
    response = authenticated_client.get(_url(trigger_with_runs), params={"solver": bad})
    assert response.status_code == 422, response.text


def test_the_search_matches_a_run_id_or_an_execution_id(authenticated_client, trigger_with_runs):
    url = _url(trigger_with_runs)
    assert _ids(authenticated_client.get(url, params={"q": "REFUSED"})) == ["trun_refused"]
    assert _ids(authenticated_client.get(url, params={"q": "exe_run_b"})) == ["trun_b"]
    assert authenticated_client.get(url, params={"q": "x" * 101}).status_code == 422


def test_sorting_by_duration_and_by_objective(authenticated_client, trigger_with_runs):
    url = _url(trigger_with_runs)

    by_duration = _ids(
        authenticated_client.get(url, params={"sort_by": "execution_time_ms", "order": "desc"})
    )
    by_objective = _ids(
        authenticated_client.get(url, params={"sort_by": "objective_value", "order": "asc"})
    )

    # The refused run has no duration and sorts last.
    assert by_duration == ["trun_b", "trun_a", "trun_c", "trun_refused"]
    # Runs with no objective sort last, newest first among themselves.
    assert by_objective == ["trun_a", "trun_b", "trun_refused", "trun_c"]


@pytest.mark.parametrize("params", [{"sort_by": "status"}, {"order": "up"}])
def test_a_sort_outside_the_list_is_refused(authenticated_client, trigger_with_runs, params):
    response = authenticated_client.get(_url(trigger_with_runs), params=params)
    assert response.status_code == 422, response.text


def test_pages_follow_the_sort(authenticated_client, trigger_with_runs):
    params = {"sort_by": "execution_time_ms", "order": "asc", "page_size": 3}
    first = authenticated_client.get(_url(trigger_with_runs), params={**params, "page": 1})
    second = authenticated_client.get(_url(trigger_with_runs), params={**params, "page": 2})

    assert _ids(first) == ["trun_c", "trun_a", "trun_b"]
    assert _ids(second) == ["trun_refused"]
    assert first.json()["total"] == second.json()["total"] == 4


def test_another_organizations_trigger_stays_hidden(
    authenticated_client,
    db_session: Session,
    test_organization_2,
    test_user_2,
):
    doc = _create_doc(db_session, test_organization_2, test_user_2)
    version = _create_version(db_session, doc)
    foreign, _ = _create_trigger(db_session, test_organization_2, test_user_2, doc, version)

    response = authenticated_client.get(_url(foreign), params={"solver": "jaos"})
    assert response.status_code == 404


def test_an_anonymous_caller_is_refused_before_the_options_are_read(
    client: TestClient, trigger_with_runs
):
    response = client.get(_url(trigger_with_runs), params={"sort_by": "not-a-column"})
    assert response.status_code == 401
