"""Joining, leaving, deleting and handing over: what a team could not do from the page.

- an invite opened the workspace at once, with no question asked;
- an invite was useless while registration was closed;
- a member could not leave, and deleting a workspace left no trace;
- an owner could delete their account and leave the organization to nobody;
- none of it reached the bell of the people it happened to.
"""

import threading
from datetime import timedelta

import pytest
from sqlalchemy.orm import sessionmaker

from app.models.audit_log import AuditAction, AuditLog
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.user import User
from app.models.workspace import InviteMethod, Workspace, WorkspaceInvite, WorkspaceMember
from app.services.ownership_service import refuse_to_orphan_organization, transfer_ownership
from app.services.platform_settings_service import PlatformSettingsService
from app.shared.core.http_errors import CodedHTTPException
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.id_generator import generate_id
from tests.test_team_workspace_fixes import _PASSWORD, _invite, _org, _signup, _user, _workspace


@pytest.fixture
def team(db_session):
    """An organization with its owner, one editor and one workspace."""
    org = _org(db_session, "org_life")
    owner = _user(db_session, org, "usr_life_owner", "owner@life.test", "Olive Owner")
    editor = _user(db_session, org, "usr_life_editor", "editor@life.test", "Eddie Editor")
    org.owner_user_id = owner.id
    db_session.commit()
    ws = _workspace(db_session, org, owner)
    _join(db_session, ws, editor, "editor")
    return {"org": org, "owner": owner, "editor": editor, "ws": ws}


def _join(db, ws: Workspace, user: User, role: str) -> None:
    db.add(
        WorkspaceMember(
            id=generate_id("wkm_"),
            workspace_id=ws.id,
            user_id=user.id,
            organization_id=ws.organization_id,
            role=role,
            joined_at=utcnow(),
        )
    )
    db.commit()


def _is_member(db, ws: Workspace, user: User) -> bool:
    return (
        db.query(WorkspaceMember).filter_by(workspace_id=ws.id, user_id=user.id).first() is not None
    )


def _bell(db, user: User) -> list[Notification]:
    return db.query(Notification).filter_by(user_id=user.id).order_by(Notification.created_at).all()


def _actions(db, org: Organization) -> list[str]:
    return [r.action for r in db.query(AuditLog).filter_by(organization_id=org.id).all()]


class TestInvitePreview:
    URL = "/api/v2/workspaces/invites/preview"

    def test_it_names_the_workspace_and_the_role_and_writes_nothing(
        self, client, db_session, mock_auth, team
    ):
        guest = _user(db_session, team["org"], "usr_life_guest", "guest@life.test", "Gus")
        token = _invite(db_session, team["ws"], team["owner"], role="solver")

        mock_auth(guest)
        resp = client.post(self.URL, json={"token": token})

        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "workspace_id": team["ws"].id,
            "workspace_name": "Team WS",
            "organization_name": team["org"].name,
            "role": "solver",
            "already_member": False,
        }
        assert not _is_member(db_session, team["ws"], guest)
        assert _bell(db_session, team["owner"]) == []

    def test_a_member_sees_the_role_they_hold_not_the_one_offered(
        self, client, db_session, mock_auth, team
    ):
        token = _invite(db_session, team["ws"], team["owner"], role="viewer")
        mock_auth(team["editor"])

        body = client.post(self.URL, json={"token": token}).json()

        assert body["already_member"] is True
        assert body["role"] == "editor"

    def test_it_refuses_what_accepting_would_refuse(self, client, db_session, mock_auth, team):
        other_org = _org(db_session, "org_life_other")
        stranger = _user(db_session, other_org, "usr_life_out", "out@life.test")
        token = _invite(db_session, team["ws"], team["owner"])
        expired = _invite(
            db_session, team["ws"], team["owner"], created_at=utcnow() - timedelta(days=8)
        )
        addressed = _invite(
            db_session,
            team["ws"],
            team["owner"],
            method=InviteMethod.EMAIL.value,
            email="somebody@example.com",
        )

        mock_auth(stranger)
        foreign = client.post(self.URL, json={"token": token})
        mock_auth(team["editor"])
        answers = {
            name: client.post(self.URL, json={"token": value})
            for name, value in (("expired", expired), ("email", addressed), ("fake", "nope"))
        }

        assert (foreign.status_code, foreign.json()["code"]) == (403, "invite.other_organization")
        assert {k: (r.status_code, r.json()["code"]) for k, r in answers.items()} == {
            "expired": (400, "invite.expired"),
            "email": (403, "invite.other_email"),
            "fake": (404, "invite.not_found"),
        }

    def test_nobody_signed_in_gets_401(self, client, db_session, team):
        token = _invite(db_session, team["ws"], team["owner"])
        assert client.post(self.URL, json={"token": token}).status_code == 401


class TestInviteWhileRegistrationIsClosed:
    @pytest.fixture(autouse=True)
    def _closed(self, db_session):
        PlatformSettingsService.set(db_session, "REGISTRATION_ENABLED", "false")
        db_session.commit()

    def test_an_invited_person_creates_an_account(self, client, db_session, team):
        token = _invite(db_session, team["ws"], team["owner"], role="viewer")

        resp = _signup(client, "invited@example.com", invite_token=token)

        assert resp.status_code == 201, resp.text
        user = db_session.query(User).filter_by(email="invited@example.com").one()
        assert user.organization_id == team["org"].id
        assert user.role == "member"
        assert _is_member(db_session, team["ws"], user)

    @pytest.mark.parametrize("bad", ["unknown", "revoked", "expired"])
    def test_a_bad_invite_opens_nothing(self, client, db_session, team, bad):
        token = "not-a-token"
        if bad != "unknown":
            age = timedelta(days=8 if bad == "expired" else 0)
            token = _invite(db_session, team["ws"], team["owner"], created_at=utcnow() - age)
        if bad == "revoked":
            db_session.query(WorkspaceInvite).update({"is_revoked": True})
            db_session.commit()

        resp = _signup(client, "crook@example.com", invite_token=token)

        assert resp.status_code in (400, 404), resp.text
        assert resp.json()["code"].startswith("invite.")
        assert db_session.query(User).filter_by(email="crook@example.com").count() == 0

    def test_without_an_invite_it_stays_closed(self, client, db_session):
        resp = _signup(client, "stranger@example.com", organization_name="Strangers")
        assert resp.status_code == 503
        assert db_session.query(User).filter_by(email="stranger@example.com").count() == 0

    def test_the_signup_page_can_ask_what_the_link_is_for(self, client, db_session, team):
        token = _invite(db_session, team["ws"], team["owner"], role="viewer")

        ok = client.post("/api/v2/auth/signup/invite", json={"invite_token": token})
        bad = client.post("/api/v2/auth/signup/invite", json={"invite_token": "nope"})

        assert ok.status_code == 200, ok.text
        assert ok.json() == {
            "workspace_name": "Team WS",
            "organization_name": team["org"].name,
            "role": "viewer",
        }
        assert (bad.status_code, bad.json()["code"]) == (404, "invite.not_found")


class TestLeavingAWorkspace:
    def test_a_member_leaves_and_can_come_back_with_a_live_link(
        self, client, db_session, mock_auth, team
    ):
        token = _invite(db_session, team["ws"], team["owner"], role="viewer")
        mock_auth(team["editor"])

        left = client.post(f"/api/v2/workspaces/{team['ws'].id}/members/leave")

        assert left.status_code == 204, left.text
        assert not _is_member(db_session, team["ws"], team["editor"])
        assert AuditAction.MEMBER_LEAVE.value in _actions(db_session, team["org"])
        assert client.get(f"/api/v2/workspaces/{team['ws'].id}").status_code == 403
        back = client.post("/api/v2/workspaces/invites/accept", json={"token": token})
        assert back.status_code == 200, back.text
        assert back.json()["already_member"] is False

    def test_the_owner_cannot_leave(self, client, db_session, mock_auth, team):
        mock_auth(team["owner"])
        resp = client.post(f"/api/v2/workspaces/{team['ws'].id}/members/leave")
        assert (resp.status_code, resp.json()["code"]) == (400, "workspace.owner_cannot_leave")
        assert _is_member(db_session, team["ws"], team["owner"])

    def test_outsiders_are_refused(self, client, db_session, mock_auth, team):
        url = f"/api/v2/workspaces/{team['ws'].id}/members/leave"
        assert client.post(url).status_code == 401

        colleague = _user(db_session, team["org"], "usr_life_col", "col@life.test")
        mock_auth(colleague)
        assert client.post(url).status_code == 403

        stranger = _user(db_session, _org(db_session, "org_life_x"), "usr_life_x", "x@life.test")
        mock_auth(stranger)
        assert client.post(url).status_code == 404


class TestDeletingAWorkspace:
    def test_it_is_audited_and_the_members_are_told(self, client, db_session, mock_auth, team):
        mock_auth(team["owner"])

        resp = client.delete(f"/api/v2/workspaces/{team['ws'].id}")

        assert resp.status_code == 204, resp.text
        assert AuditAction.WORKSPACE_DELETE.value in _actions(db_session, team["org"])
        assert [n.type for n in _bell(db_session, team["editor"])] == ["workspace_deleted"]
        assert _bell(db_session, team["owner"]) == []

    def test_a_workspace_admin_who_is_not_the_owner_is_refused(
        self, client, db_session, mock_auth, team
    ):
        admin = _user(db_session, team["org"], "usr_life_adm", "adm@life.test")
        _join(db_session, team["ws"], admin, "admin")
        mock_auth(admin)

        assert client.delete(f"/api/v2/workspaces/{team['ws'].id}").status_code == 403
        db_session.refresh(team["ws"])
        assert team["ws"].is_active is True


class TestTeamNotifications:
    def test_an_invited_colleague_hears_of_it_without_the_token(
        self, client, db_session, mock_auth, team
    ):
        guest = _user(db_session, team["org"], "usr_life_inv", "inv@example.com")
        mock_auth(team["owner"])

        resp = client.post(
            f"/api/v2/workspaces/{team['ws'].id}/invites/email",
            json={"email": "inv@example.com", "role": "editor"},
        )

        assert resp.status_code == 201, resp.text
        (row,) = _bell(db_session, guest)
        assert row.type == "workspace_invited"
        assert row.data == {
            "workspace_id": team["ws"].id,
            "workspace_name": "Team WS",
            "actor_name": "Olive Owner",
            "role": "editor",
        }
        assert row.link is None

    def test_inviting_an_address_of_another_organization_tells_nobody(
        self, client, db_session, mock_auth, team
    ):
        """A row there would show one organization's names to another."""
        outsider = _user(db_session, _org(db_session, "org_life_y"), "usr_life_y", "y@example.com")
        mock_auth(team["owner"])
        client.post(
            f"/api/v2/workspaces/{team['ws'].id}/invites/email",
            json={"email": "y@example.com", "role": "editor"},
        )
        assert _bell(db_session, outsider) == []

    def test_whoever_made_the_invite_hears_it_was_used_once(
        self, client, db_session, mock_auth, team
    ):
        guest = _user(db_session, team["org"], "usr_life_new", "new@life.test", "Nia New")
        token = _invite(db_session, team["ws"], team["owner"], role="solver")
        mock_auth(guest)

        for _ in range(2):
            assert client.post(
                "/api/v2/workspaces/invites/accept", json={"token": token}
            ).is_success

        (row,) = _bell(db_session, team["owner"])
        assert row.type == "workspace_joined"
        assert row.data["member_name"] == "Nia New"
        assert row.data["role"] == "solver"

    def test_a_role_change_and_a_removal_reach_the_member(
        self, client, db_session, mock_auth, team
    ):
        url = f"/api/v2/workspaces/{team['ws'].id}/members/{team['editor'].id}"
        mock_auth(team["owner"])

        assert client.patch(url, json={"role": "editor"}).is_success  # no change, no news
        assert client.patch(url, json={"role": "viewer"}).is_success
        assert client.delete(url).status_code == 204

        rows = _bell(db_session, team["editor"])
        assert [r.type for r in rows] == ["workspace_role_changed", "workspace_removed"]
        assert rows[0].data["role"] == "viewer"


class TestTransferringTheOrganization:
    URL = "/api/v2/organization/transfer-ownership"

    def test_the_new_owner_owns_it_and_the_old_one_stays(self, client, db_session, mock_auth, team):
        mock_auth(team["owner"])

        resp = client.post(
            self.URL, json={"new_owner_id": team["editor"].id, "password": _PASSWORD}
        )

        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "new_owner_id": team["editor"].id,
            "new_owner_name": "Eddie Editor",
        }
        db_session.refresh(team["org"])
        assert team["org"].owner_user_id == team["editor"].id
        assert AuditAction.OWNERSHIP_TRANSFER.value in _actions(db_session, team["org"])
        assert [n.type for n in _bell(db_session, team["editor"])] == ["ownership_received"]
        assert _is_member(db_session, team["ws"], team["owner"])

    def test_a_wrong_password_changes_nothing(self, client, db_session, mock_auth, team):
        mock_auth(team["owner"])
        resp = client.post(self.URL, json={"new_owner_id": team["editor"].id, "password": "nope"})
        assert (resp.status_code, resp.json()["code"]) == (403, "organization.wrong_password")
        db_session.refresh(team["org"])
        assert team["org"].owner_user_id == team["owner"].id

    def test_only_an_active_member_of_this_organization_can_receive_it(
        self, client, db_session, mock_auth, team
    ):
        gone = _user(db_session, team["org"], "usr_life_gone", "gone@life.test")
        gone.is_active = False
        outsider = _user(db_session, _org(db_session, "org_life_z"), "usr_life_z", "z@life.test")
        db_session.commit()
        mock_auth(team["owner"])

        for target in (gone.id, outsider.id, team["owner"].id, "usr_nobody"):
            resp = client.post(self.URL, json={"new_owner_id": target, "password": _PASSWORD})
            assert (resp.status_code, resp.json()["code"]) == (
                404,
                "organization.member_not_found",
            ), target

        listed = client.get("/api/v2/organization/possible-owners")
        assert [m["id"] for m in listed.json()] == [team["editor"].id]

    def test_a_member_cannot_list_or_take_it(self, client, db_session, mock_auth, team):
        body = {"new_owner_id": team["editor"].id, "password": _PASSWORD}
        assert client.post(self.URL, json=body).status_code == 401

        mock_auth(team["editor"])
        assert client.post(self.URL, json=body).status_code == 403
        assert client.get("/api/v2/organization/possible-owners").status_code == 403


class TestAnOwnerDeletingTheirAccount:
    BODY = {"password": _PASSWORD, "confirmation": "DELETE"}

    def _delete(self, client):
        return client.request("DELETE", "/api/v2/user/account", json=self.BODY)

    def test_it_is_refused_until_the_organization_has_another_owner(
        self, client, db_session, mock_auth, team
    ):
        mock_auth(team["owner"])
        refused = self._delete(client)
        assert (refused.status_code, refused.json()["code"]) == (
            409,
            "account.transfer_ownership_first",
        )
        assert db_session.get(User, team["owner"].id) is not None

        moved = client.post(
            "/api/v2/organization/transfer-ownership",
            json={"new_owner_id": team["editor"].id, "password": _PASSWORD},
        )
        assert moved.is_success, moved.text
        assert self._delete(client).status_code == 200
        db_session.expire_all()
        assert db_session.get(User, "usr_life_owner") is None
        assert db_session.get(Organization, "org_life").owner_user_id == "usr_life_editor"

    def test_a_member_who_owns_nothing_can_leave(self, client, db_session, mock_auth, team):
        mock_auth(team["editor"])
        assert self._delete(client).status_code == 200
        db_session.expire_all()
        assert db_session.get(Organization, "org_life").owner_user_id == "usr_life_owner"

    def test_with_nobody_active_left_the_erasure_goes_ahead(
        self, client, db_session, mock_auth, team
    ):
        team["editor"].is_active = False
        db_session.commit()
        mock_auth(team["owner"])
        assert self._delete(client).status_code == 200

    def test_a_transfer_in_flight_makes_the_deletion_wait(self, db_engine, db_session, team):
        """Both decide on ``owner_user_id``. The second reads what the first wrote."""
        session = sessionmaker(bind=db_engine)
        ids = {k: team[k].id for k in ("org", "owner", "editor")}
        db_session.commit()
        outcome: list[str] = []
        started = threading.Event()

        def delete_the_receiver() -> None:
            with session() as other:
                started.set()
                try:
                    refuse_to_orphan_organization(other, other.get(User, ids["editor"]))
                    outcome.append("allowed")
                except CodedHTTPException as exc:
                    outcome.append(exc.code)
                finally:
                    other.rollback()

        with session() as first:
            transfer_ownership(first, ids["org"], first.get(User, ids["owner"]), ids["editor"])
            worker = threading.Thread(target=delete_the_receiver)
            worker.start()
            assert started.wait(5)
            worker.join(1)
            assert worker.is_alive(), "the deletion did not wait for the transfer"
            first.commit()
        worker.join(10)

        assert outcome == ["account.transfer_ownership_first"]
