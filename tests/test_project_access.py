"""Every door that opens a model asks the same question, in the model's own workspace.

A route says what it wants the model for (read it, edit it, solve it) and
``app/api/v2/_access.py`` decides the role that takes and whether an archived
model is admitted. Before that module each route had to remember both, and six
of them did not: anybody in the organization who knew an id got through.

Each door is tested twice. Whoever is not in the workspace, or whose role there
is too low, gets a 403. Whoever holds the role still gets their work done, because
a wall that refuses everybody passes the first test.

Requests authenticate with real API keys, one per member of the team.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.api.v2._access import ARCHIVED_DETAIL
from app.domains.solver.tasks.comparison_tasks import run_solver_comparison
from app.models import Organization, User
from app.models.builder_document import ModelBuilderDocument
from app.models.llm_conversation import LLMConversation
from app.models.model_project import ModelProject, ModelProjectDataset, ModelProjectVersion
from app.models.model_version import ModelVersion
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.services.auth.api_key_service import APIKeyService
from app.services.platform_settings_service import PlatformSettingsService
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.id_generator import generate_id
from app.tasks.comparison_prepare import prepare_comparison_row
from tests.conftest import _AuthClient
from tests.test_explain_model_endpoint import _patched_client

SOURCE = """
set I;
param w{I};
var x{I} binary;
maximize total: sum{i in I} w[i] * x[i];
subject to cap: sum{i in I} x[i] <= 1;
"""
DATA = {"sets": {"I": ["a", "b"]}, "params": {"w": {"a": 2, "b": 3}}}
MODEL = {
    "name": "walled",
    "variables": [{"name": "x", "type": "integer", "lower_bound": 0, "upper_bound": 4}],
    "objective": {"sense": "maximize", "expression": "3*x"},
    "constraints": [],
}

#: Everybody in the organization who is not its owner. "outsider" is in the
#: organization and in no workspace of it.
MEMBERS = ("viewer", "solver", "editor")


@dataclass
class Team:
    """One organization, one workspace, one person per role and a model filed in it."""

    db: Session
    http: Any
    org: Organization
    workspace: Workspace
    project: ModelProject
    versions: list[ModelProjectVersion]
    dataset: ModelProjectDataset
    people: dict[str, User] = field(default_factory=dict)
    _clients: dict[str, _AuthClient] = field(default_factory=dict)

    def as_(self, who: str) -> _AuthClient:
        """A client signed in as that person, with an API key of their own."""
        if who not in self._clients:
            _, key = APIKeyService.create_api_key(
                db=self.db,
                user_id=self.people[who].id,
                organization_id=self.org.id,
                name=f"{who} key",
                prefix="ok_test_",
            )
            self.db.commit()
            self._clients[who] = _AuthClient(self.http, key)
        return self._clients[who]


def _refused(res: Any, who: str, needs: str) -> None:
    """The workspace said no, and for the reason this person has: a bare 403 could be
    another rule of the same route."""
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == (
        "You are not a member of this workspace"
        if who == "outsider"
        else f"You need {needs} role to perform this action"
    )


def _project(db: Session, org: Organization, workspace: Workspace | None) -> ModelProject:
    project = ModelProject(
        id=generate_id("mp_"),
        organization_id=org.id,
        workspace_id=workspace.id if workspace else None,
        name="Filed in a workspace" if workspace else "Open to the organization",
        status="active",
        draft_model_json=MODEL,
        draft_dsl_source=SOURCE,
    )
    db.add(project)
    db.flush()
    return project


def _version(db: Session, project: ModelProject, sequence: int) -> ModelProjectVersion:
    version = ModelProjectVersion(
        id=generate_id("mpv_"),
        model_project_id=project.id,
        organization_id=project.organization_id,
        sequence=sequence,
        commit_summary=f"v{sequence}",
        content_hash=f"hash_{project.id}_{sequence}",
        model_json=MODEL,
        dsl_source=SOURCE,
    )
    db.add(version)
    db.flush()
    return version


def _dataset(db: Session, project: ModelProject) -> ModelProjectDataset:
    dataset = ModelProjectDataset(
        id=generate_id("mpd_"),
        model_project_id=project.id,
        organization_id=project.organization_id,
        name="Q4 volumes",
        data_json=DATA,
    )
    db.add(dataset)
    db.flush()
    return dataset


@pytest.fixture
def team(db_session, client, test_organization) -> Team:
    people = {}
    for who in ("owner", "outsider", *MEMBERS):
        people[who] = User(
            id=generate_id("usr_"),
            email=f"{who}@access.example.com",
            name=who.title(),
            organization_id=test_organization.id,
            is_active=True,
        )
    db_session.add_all(people.values())
    db_session.flush()
    test_organization.owner_user_id = people["owner"].id

    now = utcnow()
    workspace = Workspace(
        id=generate_id("wks_"),
        organization_id=test_organization.id,
        name="Planning",
        is_active=True,
        created_by=people["owner"].id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(workspace)
    db_session.flush()
    for who in MEMBERS:
        db_session.add(
            WorkspaceMember(
                id=generate_id("wkm_"),
                workspace_id=workspace.id,
                user_id=people[who].id,
                organization_id=test_organization.id,
                role=WorkspaceRole(who).value,
                joined_at=now,
            )
        )
    project = _project(db_session, test_organization, workspace)
    versions = [_version(db_session, project, 1), _version(db_session, project, 2)]
    dataset = _dataset(db_session, project)
    db_session.commit()
    return Team(
        db=db_session,
        http=client,
        org=test_organization,
        workspace=workspace,
        project=project,
        versions=versions,
        dataset=dataset,
        people=people,
    )


# --------------------------------------------------------------------------- #
# Reading: a conversation about the model starts from a copy of its draft
# --------------------------------------------------------------------------- #
class TestStartingAConversationAboutAModel:
    @staticmethod
    def _start(team: Team, who: str):
        return team.as_(who).post(
            "/api/v2/llm/conversations", json={"model_project_id": team.project.id}
        )

    def test_a_non_member_is_refused(self, team):
        res = self._start(team, "outsider")
        _refused(res, "outsider", needs="viewer")

    def test_a_viewer_of_the_workspace_starts_one_from_the_model(self, team):
        res = self._start(team, "viewer")
        assert res.status_code == 201, res.text
        assert res.json()["model_project_id"] == team.project.id

    def test_an_archived_model_can_still_be_talked_about(self, team):
        """Reading is what archiving leaves open."""
        team.project.status = "archived"
        team.db.commit()
        res = self._start(team, "viewer")
        assert res.status_code == 201, res.text

    def test_a_model_in_no_workspace_is_open_to_the_organization(self, team):
        team.project.workspace_id = None
        team.db.commit()
        res = self._start(team, "outsider")
        assert res.status_code == 201, res.text


# --------------------------------------------------------------------------- #
# Reading: the explainers put the model, or two versions of it, into words
# --------------------------------------------------------------------------- #
class TestExplainingAModel:
    @staticmethod
    def _explain(team: Team, who: str, route: str, body: dict[str, Any]):
        """Ask in a conversation of the caller's own, which anybody can have."""
        conversation = LLMConversation(
            id=generate_id("conv_"),
            organization_id=team.org.id,
            user_id=team.people[who].id,
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(hours=1),
        )
        team.db.add(conversation)
        team.db.commit()
        with _patched_client():
            return team.as_(who).post(
                f"/api/v2/llm/conversations/{conversation.id}/{route}", json=body
            )

    def _model(self, team: Team, who: str):
        return self._explain(team, who, "explain-model", {"project_id": team.project.id})

    def _diff(self, team: Team, who: str):
        first, second = team.versions
        return self._explain(
            team,
            who,
            "explain-diff",
            {
                "project_id": team.project.id,
                "from_version_id": first.id,
                "to_version_id": second.id,
            },
        )

    def test_a_non_member_gets_no_explanation_of_the_model(self, team):
        res = self._model(team, "outsider")
        _refused(res, "outsider", needs="viewer")

    def test_a_viewer_gets_the_model_explained(self, team):
        res = self._model(team, "viewer")
        assert res.status_code == 200, res.text
        assert "event: done" in res.text

    def test_a_non_member_gets_no_explanation_of_a_change(self, team):
        res = self._diff(team, "outsider")
        _refused(res, "outsider", needs="viewer")

    def test_a_viewer_gets_the_change_explained(self, team):
        res = self._diff(team, "viewer")
        assert res.status_code == 200, res.text
        assert "event: done" in res.text


# --------------------------------------------------------------------------- #
# Reading: a compile that names a dataset puts its numbers in the answer
# --------------------------------------------------------------------------- #
class TestCompilingAgainstADataset:
    @staticmethod
    def _compile(team: Team, who: str):
        return team.as_(who).post(
            "/api/v2/dsl/compile", json={"source": SOURCE, "dataset_id": team.dataset.id}
        )

    def test_a_non_member_is_refused(self, team):
        """Only the dataset's id arrives. Its model's workspace still decides."""
        res = self._compile(team, "outsider")
        _refused(res, "outsider", needs="viewer")

    def test_a_viewer_of_the_workspace_compiles_it(self, team):
        res = self._compile(team, "viewer")
        assert res.status_code == 200, res.text
        assert res.json()["ok"] is True
        assert res.json()["problem"]["objective"]["expression"] == "2*x_a + 3*x_b"


# --------------------------------------------------------------------------- #
# Editing: a trigger is a change to what the model does on its own
# --------------------------------------------------------------------------- #
class TestCreatingATrigger:
    @staticmethod
    def _create(team: Team, who: str, project: ModelProject | None = None, **body: Any):
        project = project or team.project
        version = (
            team.db.query(ModelProjectVersion)
            .filter(ModelProjectVersion.model_project_id == project.id)
            .order_by(ModelProjectVersion.sequence)
            .first()
        )
        return team.as_(who).post(
            "/api/v2/triggers/",
            json={
                "name": "Nightly re-plan",
                "model_project_id": project.id,
                "model_project_version_id": version.id,
                "webhook_url": "https://example.com/hook",
                **body,
            },
        )

    @pytest.mark.parametrize("who", ["outsider", "viewer", "solver"])
    def test_anybody_below_editor_is_refused(self, team, who):
        res = self._create(team, who)
        _refused(res, who, needs="editor")

    def test_an_editor_of_the_workspace_creates_it(self, team):
        res = self._create(team, "editor")
        assert res.status_code == 201, res.text
        assert res.json()["model_project_id"] == team.project.id

    def test_an_archived_model_gets_no_new_trigger(self, team):
        team.project.status = "archived"
        team.db.commit()
        res = self._create(team, "editor")
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == ARCHIVED_DETAIL


class TestTheWorkspaceOfATrigger:
    """A trigger is never more open than the model it fires.

    It carries a workspace of its own, written from the request, and nothing
    compared it with the model's. Leaving it out filed the trigger in no
    workspace, open to the whole organization, with the results of a model that
    is not.
    """

    @staticmethod
    def _another_workspace(team: Team, member: str) -> Workspace:
        now = utcnow()
        other = Workspace(
            id=generate_id("wks_"),
            organization_id=team.org.id,
            name="Purchasing",
            is_active=True,
            created_by=team.people["owner"].id,
            created_at=now,
            updated_at=now,
        )
        team.db.add(other)
        team.db.flush()
        team.db.add(
            WorkspaceMember(
                id=generate_id("wkm_"),
                workspace_id=other.id,
                user_id=team.people[member].id,
                organization_id=team.org.id,
                role=WorkspaceRole.EDITOR.value,
                joined_at=now,
            )
        )
        team.db.commit()
        return other

    @staticmethod
    def _builder_document(team: Team) -> dict[str, str]:
        now = utcnow()
        document = ModelBuilderDocument(
            id=generate_id("bld_"),
            organization_id=team.org.id,
            created_by=team.people["owner"].id,
            name="Drawn on the canvas",
            canvas_json={"nodes": [], "edges": []},
            model_json=MODEL,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        team.db.add(document)
        team.db.flush()
        version = ModelVersion(
            id=generate_id("ver_"),
            document_id=document.id,
            organization_id=team.org.id,
            canvas_json={"nodes": [], "edges": []},
            change_summary="Initial version",
            is_named=True,
            version_name="v1",
            sequence=1,
            created_at=now,
        )
        team.db.add(version)
        team.db.commit()
        return {"document_id": document.id, "version_id": version.id}

    def _open_model(self, team: Team, source: str) -> dict[str, str]:
        """A model the whole organization can open, as the body of a trigger names it."""
        if source == "document":
            return self._builder_document(team)
        project = _project(team.db, team.org, None)
        version = _version(team.db, project, 1)
        team.db.commit()
        return {"model_project_id": project.id, "model_project_version_id": version.id}

    @staticmethod
    def _create(team: Team, who: str, model: dict[str, str], **body: Any):
        return team.as_(who).post(
            "/api/v2/triggers/",
            json={
                "name": "Nightly re-plan",
                "webhook_url": "https://example.com/hook",
                **model,
                **body,
            },
        )

    @staticmethod
    def _filed_model(team: Team) -> dict[str, str]:
        return {
            "model_project_id": team.project.id,
            "model_project_version_id": team.versions[0].id,
        }

    def test_it_is_the_one_of_its_model_when_the_request_leaves_it_out(self, team):
        created = self._create(team, "editor", self._filed_model(team))
        assert created.status_code == 201, created.text
        assert created.json()["workspace_id"] == team.workspace.id

        url = f"/api/v2/triggers/{created.json()['id']}"
        assert team.as_("viewer").get(url).status_code == 200
        assert team.as_("outsider").get(url).status_code == 403
        assert team.as_("outsider").get("/api/v2/triggers/").json() == []

    def test_the_one_of_its_model_can_be_sent(self, team):
        res = self._create(team, "editor", self._filed_model(team), workspace_id=team.workspace.id)
        assert res.status_code == 201, res.text
        assert res.json()["workspace_id"] == team.workspace.id

    def test_another_one_is_refused(self, team):
        """Even by somebody who is an editor in both: the model decides."""
        other = self._another_workspace(team, "editor")
        res = self._create(team, "editor", self._filed_model(team), workspace_id=other.id)
        assert res.status_code == 422, res.text
        assert team.as_("owner").get("/api/v2/triggers/").json() == []

    @pytest.mark.parametrize("source", ["project", "document"])
    @pytest.mark.parametrize("stray", ["the model", "its version"])
    def test_an_id_of_a_second_model_is_refused(self, team, source, stray):
        """Only one of the two would be checked, and the other one could be what fires.

        A builder document of your own plus the id of a version you cannot open
        made a trigger that solved that version, in any organization.
        """
        other = self._builder_document(team) if source == "project" else self._filed_model(team)
        stray_id = dict([list(other.items())[0 if stray == "the model" else 1]])
        res = self._create(team, "outsider", self._open_model(team, source), **stray_id)
        assert res.status_code == 422, res.text
        assert team.as_("owner").get("/api/v2/triggers/").json() == []

    @pytest.mark.parametrize("source", ["project", "document"])
    def test_a_model_in_none_can_be_fired_from_one(self, team, source):
        res = self._create(
            team, "editor", self._open_model(team, source), workspace_id=team.workspace.id
        )
        assert res.status_code == 201, res.text
        assert res.json()["workspace_id"] == team.workspace.id

    @pytest.mark.parametrize("source", ["project", "document"])
    @pytest.mark.parametrize("who", ["outsider", "viewer", "solver"])
    def test_filing_a_trigger_in_a_workspace_takes_an_editor_of_it(self, team, source, who):
        res = self._create(
            team, who, self._open_model(team, source), workspace_id=team.workspace.id
        )
        _refused(res, who, needs="editor")

    @pytest.mark.parametrize("source", ["project", "document"])
    def test_one_the_organization_does_not_have_is_not_found(self, team, source):
        res = self._create(
            team, "owner", self._open_model(team, source), workspace_id="wks_somebody_else"
        )
        assert res.status_code == 404, res.text

    @pytest.mark.parametrize("source", ["project", "document"])
    def test_a_model_in_none_leaves_its_trigger_in_none(self, team, source):
        res = self._create(team, "outsider", self._open_model(team, source))
        assert res.status_code == 201, res.text
        assert res.json()["workspace_id"] is None


# --------------------------------------------------------------------------- #
# Solving: the pipeline links the run to the model or the dataset it names
# --------------------------------------------------------------------------- #
_OF_THE_PROJECT = "source_kind=model_project&source_id={project}"
_MULTI_OBJECTIVE = {
    "problem": MODEL,
    "config": {
        "mode": "epsilon",
        "objectives": [
            {"name": "gain", "expression": "3*x", "sense": "maximize"},
            {"name": "use", "expression": "x", "sense": "minimize"},
        ],
    },
}
SOLVES = {
    "solve": (f"/api/v2/solve?{_OF_THE_PROJECT}", MODEL),
    "async": (f"/api/v2/solve/async?{_OF_THE_PROJECT}", MODEL),
    "async, naming only the dataset": ("/api/v2/solve/async?dataset_id={dataset}", MODEL),
    "multi-objective": (f"/api/v2/solve/multi-objective?{_OF_THE_PROJECT}", _MULTI_OBJECTIVE),
}


@pytest.mark.parametrize("door", SOLVES)
class TestSolvingOnBehalfOfAModel:
    @staticmethod
    def _solve(team: Team, who: str, door: str, project: str | None = None):
        url, body = SOLVES[door]
        return team.as_(who).post(
            url.format(project=project or team.project.id, dataset=team.dataset.id), json=body
        )

    @pytest.mark.parametrize("who", ["outsider", "viewer"])
    def test_anybody_below_solver_is_refused(self, team, door, who):
        res = self._solve(team, who, door)
        _refused(res, who, needs="solver")

    def test_a_solver_of_the_workspace_solves_it(self, team, door):
        res = self._solve(team, "solver", door)
        assert res.status_code == 200, res.text

    def test_an_id_the_organization_does_not_have_is_not_solved_unlinked(self, team, door):
        """It used to solve and leave the run tied to nothing."""
        url, body = SOLVES[door]
        res = team.as_("solver").post(url.format(project="mp_gone", dataset="mpd_gone"), json=body)
        assert res.status_code == 404, res.text
        assert res.json()["detail"] in ("Project not found", "Dataset not found")

    def test_an_archived_model_is_not_solved(self, team, door):
        team.project.status = "archived"
        team.db.commit()
        res = self._solve(team, "solver", door)
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == ARCHIVED_DETAIL

    def test_a_refused_solve_does_not_spend_one_of_the_day(self, team, door, real_rate_limiter):
        PlatformSettingsService.set(team.db, "instance_max_daily_solves", "1", "test")
        team.db.commit()
        assert self._solve(team, "outsider", door).status_code == 403
        res = self._solve(team, "solver", door)
        assert res.status_code == 200, res.text


class TestRepeatingASolveWithItsIdempotencyKey:
    """The repeat is answered from the saved run, before anything is loaded."""

    @staticmethod
    def _solve(team: Team, who: str):
        url, body = SOLVES["solve"]
        return team.as_(who).post(
            url.format(project=team.project.id),
            json=body,
            headers={"Idempotency-Key": "nightly-1"},
        )

    @pytest.mark.parametrize("who", ["outsider", "viewer"])
    def test_anybody_below_solver_does_not_get_the_saved_result(self, team, who):
        assert self._solve(team, "solver").status_code == 200
        _refused(self._solve(team, who), who, needs="solver")

    def test_a_solver_of_the_workspace_gets_the_same_run(self, team):
        first = self._solve(team, "solver")
        assert first.status_code == 200, first.text
        again = self._solve(team, "solver")
        assert again.status_code == 200, again.text
        assert again.json()["execution_id"] == first.json()["execution_id"]


# --------------------------------------------------------------------------- #
# Archived: three of these went through, and execute and preview answered 404
# --------------------------------------------------------------------------- #


def _csv() -> dict[str, tuple[str, bytes, str]]:
    return {"file": ("w.csv", b"i,value\na,2\nb,3\n", "text/csv")}


#: door -> the role it takes, its URL, and the request for a given team.
WORK = {
    "execute": (
        "solver",
        "/api/v2/models/{project}/execute",
        lambda team: {"json": {"input_data": {}}},
    ),
    "preview": (
        "solver",
        "/api/v2/models/{project}/preview",
        lambda team: {"json": {"input_data": {}}},
    ),
    "comparison": (
        "solver",
        "/api/v2/solvers/compare",
        lambda team: {"json": {"solver_names": ["scip"], "project_id": team.project.id}},
    ),
    "matrix": (
        "solver",
        "/api/v2/solvers/compare/batches",
        lambda team: {
            "json": {
                "solver_names": ["scip"],
                "project_id": team.project.id,
                "dataset_ids": [team.dataset.id],
            }
        },
    ),
    "data file": (
        "editor",
        "/api/v2/projects/{project}/datasets/import",
        lambda team: {"files": _csv()},
    ),
}


@pytest.mark.parametrize("door", WORK)
class TestWorkingOnAnArchivedModel:
    @pytest.fixture(autouse=True)
    def _queue_takes_the_task(self, monkeypatch):
        """No worker listens here, and launching is what is under test."""
        for task in (run_solver_comparison, prepare_comparison_row):
            monkeypatch.setattr(
                task, "apply_async", lambda *_a, **kw: SimpleNamespace(id=kw.get("task_id"))
            )

    @staticmethod
    def _knock(team: Team, door: str, who: str | None = None):
        role, url, request = WORK[door]
        return team.as_(who or role).post(url.format(project=team.project.id), **request(team))

    def test_it_is_refused(self, team, door):
        team.project.status = "archived"
        team.db.commit()
        res = self._knock(team, door)
        assert res.status_code == 409, res.text
        assert res.json()["detail"] == ARCHIVED_DETAIL

    def test_somebody_outside_the_workspace_is_not_told_it_is_archived(self, team, door):
        team.project.status = "archived"
        team.db.commit()
        res = self._knock(team, door, "outsider")
        _refused(res, "outsider", needs=WORK[door][0])

    def test_the_same_request_goes_through_while_it_is_active(self, team, door):
        res = self._knock(team, door)
        if door == "preview":
            # The model of this team has no input form, and saying so is the answer.
            assert res.status_code == 422, res.text
            assert "not generator-backed" in res.json()["detail"]
        else:
            assert res.status_code in (200, 202), res.text
