"""A solve that arrives through the MCP server is recorded with origin "mcp".

# CONTRACT-TEST: an MCP tool call that solves is stored with origin "mcp"; a direct
# API-key call stays "api"; an origin the caller names is kept.

``ORIGIN_MCP`` existed and nothing set it. fastapi-mcp forwards each tool call to
the API as an ordinary request carrying the caller's API key, so every MCP solve
was stored as "api" and the history's MCP filter never matched a row (QA,
2026-09-25). The MCP server now sends its tool calls through a client that adds
``MCP_CHANNEL_HEADER``, and the solve endpoints read it.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.models import ModelExecution
from app.models.model_project import ModelProject
from app.shared.constants.execution_provenance import MCP_CHANNEL_HEADER
from app.shared.utils.id_generator import generate_id

_LP = {
    "variables": [{"name": "x", "type": "continuous", "lower_bound": 0, "upper_bound": 4}],
    "objective": {"sense": "maximize", "expression": "x"},
    "constraints": [{"name": "c", "expression": "x <= 3"}],
}


def _stored(db_session: Session, execution_id: str) -> ModelExecution:
    db_session.expire_all()
    execution = db_session.get(ModelExecution, execution_id)
    assert execution is not None
    return execution


def _project(db_session: Session, org_id: str) -> ModelProject:
    project = ModelProject(
        id=generate_id("mp_"),
        organization_id=org_id,
        name="MCP origin project",
        status="active",
        draft_model_json=_LP,
    )
    db_session.add(project)
    db_session.commit()
    return project


async def _call_tool(app, tool_name: str, arguments: dict, authorization: str | None):
    """Run one tool through the mounted MCP server, the way a client's call runs."""
    mcp = app.state.mcp
    headers = {"authorization": authorization} if authorization else {}
    result = await mcp._execute_api_tool(
        client=mcp._http_client,
        tool_name=tool_name,
        arguments=arguments,
        operation_map=mcp.operation_map,
        http_request_info=SimpleNamespace(headers=headers),
    )
    return json.loads(result[0].text)


def test_the_mcp_server_marks_every_tool_call(app):
    assert app.state.mcp._http_client.headers[MCP_CHANNEL_HEADER] == "mcp"


async def test_a_solve_through_the_mcp_server_is_an_mcp_run(
    app, client, db_session: Session, test_api_key
):
    body = await _call_tool(app, "solve_problem", dict(_LP), f"Bearer {test_api_key.plaintext}")
    assert body["status"] == "optimal"
    assert _stored(db_session, body["execution_id"]).origin == "mcp"


async def test_a_project_solve_through_the_mcp_server_is_an_mcp_run(
    app, client, db_session: Session, test_api_key, test_organization
):
    project = _project(db_session, test_organization.id)
    body = await _call_tool(
        app,
        "solve_model_project",
        {"project_id": project.id},
        f"Bearer {test_api_key.plaintext}",
    )
    assert _stored(db_session, body["execution_id"]).origin == "mcp"


async def test_an_mcp_tool_call_without_a_key_is_refused_and_stores_nothing(
    app, client, db_session: Session, test_organization
):
    with pytest.raises(Exception, match="Status code: 401"):
        await _call_tool(app, "solve_problem", dict(_LP), None)
    db_session.expire_all()
    stored = (
        db_session.query(ModelExecution)
        .filter(ModelExecution.organization_id == test_organization.id)
        .count()
    )
    assert stored == 0


def test_a_direct_api_call_marked_mcp_is_an_mcp_run(authenticated_client, db_session):
    response = authenticated_client.post(
        "/api/v2/solve", json=_LP, headers={MCP_CHANNEL_HEADER: "mcp"}
    )
    assert response.status_code == 200, response.text
    assert _stored(db_session, response.json()["execution_id"]).origin == "mcp"


def test_an_unknown_channel_value_is_still_an_api_run(authenticated_client, db_session):
    response = authenticated_client.post(
        "/api/v2/solve", json=_LP, headers={MCP_CHANNEL_HEADER: "something-else"}
    )
    assert response.status_code == 200, response.text
    assert _stored(db_session, response.json()["execution_id"]).origin == "api"


def test_an_origin_the_mcp_caller_names_is_kept(authenticated_client, db_session):
    response = authenticated_client.post(
        "/api/v2/solve?origin=template", json=_LP, headers={MCP_CHANNEL_HEADER: "mcp"}
    )
    assert response.status_code == 200, response.text
    assert _stored(db_session, response.json()["execution_id"]).origin == "template"


# The project solve fell back to "visual_builder" for every caller, so an API or
# MCP solve of a project read as a run from the studio.
def test_an_api_key_project_solve_is_an_api_run(
    authenticated_client, db_session: Session, test_organization
):
    project = _project(db_session, test_organization.id)
    response = authenticated_client.post(f"/api/v2/projects/{project.id}/solve")
    assert response.status_code == 200, response.text
    assert _stored(db_session, response.json()["execution_id"]).origin == "api"


def test_a_studio_project_solve_stays_a_visual_builder_run(
    client, db_session: Session, mock_auth, test_user, test_organization
):
    mock_auth(test_user)
    project = _project(db_session, test_organization.id)
    response = client.post(f"/api/v2/projects/{project.id}/solve")
    assert response.status_code == 200, response.text
    assert _stored(db_session, response.json()["execution_id"]).origin == "visual_builder"
