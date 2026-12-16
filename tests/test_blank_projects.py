"""Opening "New model" and leaving must not add a model to the list.

The studio needs a project id before the first edit, so the row exists from the
click on. Every visit left an "Untitled Model" behind. A project nothing was ever
saved in is now left out of the web list and used again by the next visit.
"""

from datetime import timedelta

import pytest

from app.models.llm_conversation import LLMConversation, LLMMessage
from app.models.model_project import ModelProject, ModelProjectDataset
from app.shared.utils.datetime_helpers import utcnow

URL = "/api/v2/projects"
BLANK = {"name": "Untitled Model", "reuse_blank": True}


def _listed(client, **params) -> list[str]:
    resp = client.get(URL, params={"include_blank": False, **params})
    assert resp.status_code == 200, resp.text
    return [p["id"] for p in resp.json()]


def _age(db, project_id: str, **delta) -> None:
    db.query(ModelProject).filter_by(id=project_id).update(
        {"created_at": utcnow() - timedelta(**delta)}
    )
    db.commit()


def _open_new_model(client, **extra):
    return client.post(URL, json={**BLANK, **extra})


def test_a_visit_leaves_nothing_in_the_list(authenticated_client):
    created = _open_new_model(authenticated_client)
    assert created.status_code == 201, created.text

    assert _listed(authenticated_client) == []
    # The API list is unchanged for the clients that read it.
    everything = authenticated_client.get(URL).json()
    assert [p["id"] for p in everything] == [created.json()["id"]]


def test_the_first_save_puts_it_in_the_list(authenticated_client):
    pid = _open_new_model(authenticated_client).json()["id"]

    saved = authenticated_client.put(
        f"{URL}/{pid}/draft",
        json={"dsl_source": "set I := {a};"},
        headers={"If-Match": "0"},
    )

    assert saved.status_code == 200, saved.text
    assert _listed(authenticated_client) == [pid]


@pytest.mark.parametrize("kept_by", ["name", "description", "dataset", "message"])
def test_anything_of_the_users_makes_it_a_model(
    authenticated_client, db_session, test_user, kept_by
):
    pid = _open_new_model(authenticated_client).json()["id"]
    _age(db_session, pid, days=1)
    org_id = test_user.organization_id
    if kept_by in ("name", "description"):
        patched = authenticated_client.patch(f"{URL}/{pid}", json={kept_by: "Blending plan"})
        assert patched.status_code == 200, patched.text
    elif kept_by == "dataset":
        db_session.add(
            ModelProjectDataset(
                model_project_id=pid, organization_id=org_id, name="May", data_json={"sets": {}}
            )
        )
    else:
        conversation = LLMConversation(
            organization_id=org_id, user_id=test_user.id, model_project_id=pid
        )
        db_session.add(conversation)
        db_session.flush()
        db_session.add(
            LLMMessage(conversation_id=conversation.id, role="user", content="Plan my week")
        )
    db_session.commit()

    assert _listed(authenticated_client) == [pid]
    assert _open_new_model(authenticated_client).json()["id"] != pid


def test_an_abandoned_blank_is_used_again(authenticated_client, db_session):
    first = _open_new_model(authenticated_client).json()["id"]
    _age(db_session, first, hours=2)

    again = _open_new_model(authenticated_client)

    assert again.status_code == 200, again.text
    assert again.json()["id"] == first
    # It is in use now: the next tab gets one of its own.
    third = _open_new_model(authenticated_client)
    assert third.status_code == 201
    assert third.json()["id"] != first


def test_a_recent_blank_may_be_open_in_another_tab(authenticated_client):
    first = _open_new_model(authenticated_client).json()["id"]
    assert _open_new_model(authenticated_client).json()["id"] != first


def test_an_api_client_still_gets_a_new_project_every_time(authenticated_client, db_session):
    first = authenticated_client.post(URL, json={"name": "Untitled Model"}).json()["id"]
    _age(db_session, first, days=3)
    second = authenticated_client.post(URL, json={"name": "Untitled Model"})
    assert second.status_code == 201
    assert second.json()["id"] != first


def test_nobody_gets_somebody_elses_blank(authenticated_client, admin_client, db_session):
    theirs = _open_new_model(admin_client).json()["id"]
    _age(db_session, theirs, days=1)
    mine = _open_new_model(authenticated_client)
    assert mine.status_code == 201
    assert mine.json()["id"] != theirs
