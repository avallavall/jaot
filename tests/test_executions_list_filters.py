"""The executions list filters by solver, searches, and sorts.

# CONTRACT-TEST: the solver filter, the search and the sort of the executions
# lists accept only fixed values (anything else is a 422), stay inside the
# caller's organization, and keep pagination correct.

With five solvers nobody could find "the JAOS runs": the list had no solver
column, no solver filter, no search and one fixed order (QA, 2026-09-25).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import ModelExecution
from app.models.model_project import ModelProject
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.id_generator import generate_id

_ALL = "/api/v2/models/executions/all"


def _project(db: Session, org_id: str, name: str) -> ModelProject:
    project = ModelProject(
        id=generate_id("mp_"), organization_id=org_id, name=name, status="active"
    )
    db.add(project)
    db.flush()
    return project


def _run(db: Session, org_id: str, exec_id: str, minutes_ago: int = 0, **fields) -> None:
    db.add(
        ModelExecution(
            id=exec_id,
            organization_id=org_id,
            status=fields.pop("status", "completed"),
            input_data={},
            origin=fields.pop("origin", "api"),
            created_at=utcnow() - timedelta(minutes=minutes_ago),
            **fields,
        )
    )


def _ids(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()["items"]]


@pytest.fixture
def runs(db_session: Session, test_organization, test_organization_2) -> None:
    """Five runs of this organization and one of another, on different solvers."""
    org = test_organization.id
    _run(
        db_session,
        org,
        "exe_jaos_fast",
        5,
        solver_name="jaos",
        execution_time_ms=40,
        objective_value=10.0,
    )
    _run(
        db_session,
        org,
        "exe_jaos_slow",
        4,
        solver_name="jaos",
        execution_time_ms=900,
        objective_value=30.0,
    )
    _run(
        db_session,
        org,
        "exe_highs_one",
        3,
        solver_name="highs",
        execution_time_ms=300,
        objective_value=20.0,
    )
    _run(
        db_session,
        org,
        "exe_scip_fail",
        2,
        solver_name="scip",
        status="failed",
        execution_time_ms=None,
        objective_value=None,
    )
    _run(
        db_session,
        org,
        "exe_cbc_quick",
        1,
        solver_name="cbc",
        execution_time_ms=5,
        objective_value=None,
    )
    _run(
        db_session,
        test_organization_2.id,
        "exe_other_org_jaos",
        0,
        solver_name="jaos",
        execution_time_ms=1,
        objective_value=1.0,
    )
    db_session.commit()


# --- solver filter ------------------------------------------------------------


def test_the_solver_filter_lists_only_that_solvers_runs(authenticated_client, runs):
    response = authenticated_client.get(_ALL, params={"solver": "jaos"})

    assert _ids(response) == ["exe_jaos_slow", "exe_jaos_fast"]
    # Another organization's JAOS run is never counted or listed.
    assert response.json()["total"] == 2
    assert all(row["solver_name"] == "jaos" for row in response.json()["items"])


@pytest.mark.parametrize("bad", ["auto", "JAOS", "gurobi", "jaos;drop", "jaos "])
def test_an_unknown_solver_is_refused(authenticated_client, runs, bad):
    response = authenticated_client.get(_ALL, params={"solver": bad})
    assert response.status_code == 422, response.text


def test_an_empty_solver_is_no_filter(authenticated_client, runs):
    # The same as an empty status or origin.
    response = authenticated_client.get(_ALL, params={"solver": ""})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 5


def test_filters_combine(authenticated_client, runs):
    response = authenticated_client.get(_ALL, params={"solver": "scip", "status": "completed"})
    assert _ids(response) == []
    response = authenticated_client.get(_ALL, params={"solver": "scip", "status": "failed"})
    assert _ids(response) == ["exe_scip_fail"]


# --- search -------------------------------------------------------------------


def test_the_search_matches_part_of_an_execution_id(authenticated_client, runs):
    assert _ids(authenticated_client.get(_ALL, params={"q": "HIGHS_O"})) == ["exe_highs_one"]


def test_an_underscore_in_the_search_is_a_character_not_a_wildcard(
    authenticated_client, db_session, test_organization, runs
):
    # "_" is LIKE's any-character wildcard. Unescaped, "exe_jaos" would also
    # match "exeXjaos".
    _run(db_session, test_organization.id, "exeXjaos_lookalike", 9)
    db_session.commit()

    ids = _ids(authenticated_client.get(_ALL, params={"q": "exe_jaos"}))

    assert sorted(ids) == ["exe_jaos_fast", "exe_jaos_slow"]


def test_the_search_matches_the_model_name_in_each_column_a_run_names_it(
    authenticated_client, db_session, test_organization
):
    org = test_organization.id
    fleet = _project(db_session, org, "Fleet Dispatch")
    _run(db_session, org, "exe_typed", 3, model_project_id=fleet.id)
    _run(db_session, org, "exe_source", 2, source_kind="model_project", source_id=fleet.id)
    _run(db_session, org, "exe_legacy", 1, organization_model_id=fleet.id)
    _run(db_session, org, "exe_unrelated", 0)
    db_session.commit()

    ids = _ids(authenticated_client.get(_ALL, params={"q": "fleet disp"}))

    assert sorted(ids) == ["exe_legacy", "exe_source", "exe_typed"]


# CONTRACT-TEST: `source_id` is client-supplied on a solve, so a run of mine can
# point at another organization's project. Searching by that project's name
# must not find it, or the search would confirm the foreign name.
def test_the_search_never_matches_another_organizations_model(
    authenticated_client, db_session, test_organization, test_organization_2
):
    foreign = _project(db_session, test_organization_2.id, "Secret Foreign Model")
    _run(
        db_session,
        test_organization.id,
        "exe_points_abroad",
        source_kind="model_project",
        source_id=foreign.id,
    )
    db_session.commit()

    assert _ids(authenticated_client.get(_ALL, params={"q": "Secret Foreign"})) == []


def test_a_blank_search_is_no_search(authenticated_client, runs):
    assert authenticated_client.get(_ALL, params={"q": "   "}).json()["total"] == 5


def test_a_search_longer_than_the_limit_is_refused(authenticated_client, runs):
    response = authenticated_client.get(_ALL, params={"q": "x" * 101})
    assert response.status_code == 422, response.text


# --- sort ---------------------------------------------------------------------


def test_the_default_order_is_newest_first(authenticated_client, runs):
    assert _ids(authenticated_client.get(_ALL)) == [
        "exe_cbc_quick",
        "exe_scip_fail",
        "exe_highs_one",
        "exe_jaos_slow",
        "exe_jaos_fast",
    ]
    assert _ids(authenticated_client.get(_ALL, params={"order": "asc"}))[0] == "exe_jaos_fast"


def test_sorting_by_duration_puts_runs_without_one_last_both_ways(authenticated_client, runs):
    slowest = _ids(
        authenticated_client.get(_ALL, params={"sort_by": "execution_time_ms", "order": "desc"})
    )
    fastest = _ids(
        authenticated_client.get(_ALL, params={"sort_by": "execution_time_ms", "order": "asc"})
    )

    assert slowest == [
        "exe_jaos_slow",
        "exe_highs_one",
        "exe_jaos_fast",
        "exe_cbc_quick",
        "exe_scip_fail",
    ]
    assert fastest == [
        "exe_cbc_quick",
        "exe_jaos_fast",
        "exe_highs_one",
        "exe_jaos_slow",
        "exe_scip_fail",
    ]


def test_sorting_by_objective_puts_runs_without_one_last(authenticated_client, runs):
    ids = _ids(
        authenticated_client.get(_ALL, params={"sort_by": "objective_value", "order": "desc"})
    )

    assert ids[:3] == ["exe_jaos_slow", "exe_highs_one", "exe_jaos_fast"]
    # Ties among the runs with no objective fall back to newest first.
    assert ids[3:] == ["exe_cbc_quick", "exe_scip_fail"]


@pytest.mark.parametrize(
    "params",
    [
        {"sort_by": "input_data"},
        {"sort_by": "created_at; drop table users"},
        {"sort_by": "duration"},
        {"order": "sideways"},
    ],
)
def test_a_sort_outside_the_list_is_refused(authenticated_client, runs, params):
    response = authenticated_client.get(_ALL, params=params)
    assert response.status_code == 422, response.text


def test_pages_follow_the_sort_and_the_total_follows_the_filter(authenticated_client, runs):
    params = {"sort_by": "execution_time_ms", "order": "desc", "page_size": 2}

    first = authenticated_client.get(_ALL, params={**params, "page": 1})
    second = authenticated_client.get(_ALL, params={**params, "page": 2})
    third = authenticated_client.get(_ALL, params={**params, "page": 3})

    assert _ids(first) == ["exe_jaos_slow", "exe_highs_one"]
    assert _ids(second) == ["exe_jaos_fast", "exe_cbc_quick"]
    assert _ids(third) == ["exe_scip_fail"]
    assert {r.json()["total"] for r in (first, second, third)} == {5}

    filtered = authenticated_client.get(_ALL, params={**params, "solver": "jaos", "page": 1})
    assert filtered.json()["total"] == 2


# --- one model's runs ----------------------------------------------------------


def test_one_models_runs_take_the_same_options(authenticated_client, db_session, test_organization):
    org = test_organization.id
    project = _project(db_session, org, "Diet")
    _run(
        db_session,
        org,
        "exe_diet_highs",
        2,
        model_project_id=project.id,
        solver_name="highs",
        execution_time_ms=100,
    )
    _run(
        db_session,
        org,
        "exe_diet_jaos",
        1,
        model_project_id=project.id,
        solver_name="jaos",
        execution_time_ms=700,
    )
    _run(db_session, org, "exe_other_model_jaos", 0, solver_name="jaos")
    db_session.commit()
    url = f"/api/v2/models/{project.id}/executions"

    assert _ids(authenticated_client.get(url, params={"solver": "jaos"})) == ["exe_diet_jaos"]
    assert _ids(
        authenticated_client.get(url, params={"sort_by": "execution_time_ms", "order": "asc"})
    ) == ["exe_diet_highs", "exe_diet_jaos"]
    assert _ids(authenticated_client.get(url, params={"q": "diet_h"})) == ["exe_diet_highs"]
    assert authenticated_client.get(url, params={"solver": "nope"}).status_code == 422
    assert authenticated_client.get(url, params={"sort_by": "id"}).status_code == 422


# --- auth -----------------------------------------------------------------------


def test_the_options_do_not_open_the_list_to_an_anonymous_caller(client: TestClient, runs):
    response = client.get(_ALL, params={"solver": "jaos", "q": "exe", "sort_by": "objective_value"})
    assert response.status_code == 401
