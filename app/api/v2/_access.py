"""Loading what a request names, and deciding whether the caller may have it.

**Projects.** :func:`project_for` is how a route gets a model project. The route
says what it wants it for (:class:`ProjectUse`) and gets the project or an
error. The role that takes, and whether an archived project is admitted, are
decided here. A version or a dataset comes from a project already authorized
(:func:`version_of`, :func:`dataset_of`), never from an id and an organization:
those two are as open as the model they belong to. Six routes had checked the
organization and forgotten the workspace, each in its own copy of the query.

This module must not import ``model_project_service``: that one imports the
JModel compiler, and the solver domain reaches this module through
``solve_pipeline``, so the domains would stop being independent of each other.

**Runs and builder documents.** Every org-scoped query must filter by
``organization_id`` — a missing filter is a cross-tenant leak, not a bug in the usual
sense. That filter was being re-typed by hand at four call sites across the execution
and analysis endpoints: correct at all four, but correct by vigilance rather than by
construction (backend audit F-09).

One function for each, used by every caller, so the filter cannot be forgotten by
the next endpoint added.

The one for runs lived under ``routes/models/`` while those were its only callers. The explainer
and solve endpoints were re-typing the same lookup from a different package, so it
moved up to the layer they share rather than being imported across packages by its
private name (D-19).

(The solver domain has an equivalent helper of its own under
``domains/solver/routes/_helpers.py``. Unifying them means either importing another
package's private module across a layer, or moving ``HTTPException`` into the domain's
service layer — both worse than one small shared function per layer. That unification
belongs to the bounded-context extraction, not here.)
"""

from enum import Enum

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, defer

from app.api.deps import check_workspace_role, enforce_model_workspace
from app.models import ModelBuilderDocument, ModelExecution
from app.models.model_project import ModelProject, ModelProjectDataset, ModelProjectVersion
from app.models.organization import Organization
from app.models.user import User
from app.models.workspace import WorkspaceRole
from app.shared.core.http_errors import CodedHTTPException

#: Refusal shown when a write lands on an archived project. One sentence for
#: every route, because a caller that hits two of them must not have to work
#: out whether two different messages mean the same thing.
ARCHIVED_DETAIL = "This model is archived. Restore it before making changes."


class ProjectUse(Enum):
    """What a route wants a project for.

    The route names the use and nothing else. The role it takes in the project's
    workspace, and whether an archived project is admitted, are decided here, so
    no route can remember one and forget the other. There is no default use: a
    route has to say it.
    """

    #: An archived project stays readable, or the trash view would be empty.
    READ = (WorkspaceRole.VIEWER, True)
    EDIT = (WorkspaceRole.EDITOR, False)
    SOLVE = (WorkspaceRole.SOLVER, False)
    #: Rename, restore, archive and delete. Which of them an archived project
    #: takes is a question about the request, so the route answers it.
    MANAGE = (WorkspaceRole.EDITOR, True)

    def __init__(self, role: WorkspaceRole, admits_archived: bool) -> None:
        self.role = role
        self.admits_archived = admits_archived


def project_for(
    db: Session,
    project_id: str,
    org: Organization,
    user: User,
    use: ProjectUse,
    *,
    load_draft: bool = True,
) -> ModelProject:
    """Load a project the caller may put to ``use``, or raise.

    404 when the organization has no such project, 403 when it is filed in a
    workspace the caller is not a member of or where their role is too low, 409
    when it is archived and the use would change it or solve it.

    The project's own ``workspace_id`` decides: one that arrives in the request was
    written by the caller. A project filed in no workspace is open to the whole
    organization.

    ``load_draft=False`` leaves the working copy of the model in the database. It
    runs to megabytes, and a route that only needs to know whether the caller may
    go on never looks at it.
    """
    query = db.query(ModelProject).filter(
        ModelProject.id == project_id, ModelProject.organization_id == org.id
    )
    if not load_draft:
        query = query.options(
            defer(ModelProject.draft_model_json),
            defer(ModelProject.draft_canvas_json),
            defer(ModelProject.draft_dsl_source),
        )
    project = query.first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if project.workspace_id:
        check_workspace_role(db, user, org, project.workspace_id, use.role)
    if project.status == "archived" and not use.admits_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ARCHIVED_DETAIL)
    return project


def version_of(db: Session, project: ModelProject, version_id: str) -> ModelProjectVersion:
    """Load one committed version of a project already authorized, or raise 404.

    It takes the project, not an organization id: a version is as open as the
    model it belongs to, and asking for the project is what makes the caller
    pass :func:`project_for` first.
    """
    version = (
        db.query(ModelProjectVersion)
        .filter(
            ModelProjectVersion.id == version_id,
            ModelProjectVersion.model_project_id == project.id,
            ModelProjectVersion.organization_id == project.organization_id,
        )
        .first()
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    return version


def dataset_of(db: Session, project: ModelProject, dataset_id: str) -> ModelProjectDataset:
    """Load one dataset of a project already authorized, or raise 404."""
    dataset = (
        db.query(ModelProjectDataset)
        .filter(
            ModelProjectDataset.id == dataset_id,
            ModelProjectDataset.model_project_id == project.id,
            ModelProjectDataset.organization_id == project.organization_id,
        )
        .first()
    )
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return dataset


def dataset_for(
    db: Session,
    dataset_id: str,
    org: Organization,
    user: User,
    use: ProjectUse,
) -> ModelProjectDataset:
    """Load a dataset when its id is all that arrived, or raise.

    A dataset is as open as the model it belongs to, so this finds that model and
    asks :func:`project_for` the same question about it.
    """
    dataset = (
        db.query(ModelProjectDataset)
        .filter(
            ModelProjectDataset.id == dataset_id,
            ModelProjectDataset.organization_id == org.id,
        )
        .first()
    )
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    project_for(db, dataset.model_project_id, org, user, use, load_draft=False)
    return dataset


def execution_or_404(
    db: Session,
    execution_id: str,
    org: Organization,
    user: User,
) -> ModelExecution:
    """Load an execution owned by ``org``, behind its model's workspace, or raise.

    404 (not 403) on a foreign execution on purpose: telling a caller that an id
    exists but belongs to someone else is itself a leak.

    ``user`` has no default on purpose. The organization filter alone let anybody
    in the organization open a run of a model filed in a workspace they are not
    in, and a default would let the next endpoint added inherit that silently —
    the same way this function exists so the organization filter cannot be
    forgotten.
    """
    execution = (
        db.query(ModelExecution)
        .filter(
            ModelExecution.id == execution_id,
            ModelExecution.organization_id == org.id,
        )
        .first()
    )
    if not execution:
        # `detail` stays English — it is the API contract, and what a non-browser
        # client reads. The code is what a page in another language renders:
        # "Execution not found" was sitting in English inside a Spanish page.
        raise CodedHTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution not found",
            code="execution.not_found",
        )
    enforce_model_workspace(db, execution, user, org)
    return execution


def builder_document_or_404(db: Session, document_id: str, org_id: str) -> ModelBuilderDocument:
    """Load an active builder document owned by ``org_id``, or raise 404.

    Same story as :func:`execution_or_404`: it lived as a private helper in
    ``builder.py``, which ``versions.py`` was already importing by its private
    name while ``projects.py`` and ``triggers.py`` re-typed the three filters
    instead (``is_active`` among them — the one easiest to forget, and the one
    that would resurrect a deleted document).
    """
    doc = (
        db.query(ModelBuilderDocument)
        .filter(
            ModelBuilderDocument.id == document_id,
            ModelBuilderDocument.organization_id == org_id,
            ModelBuilderDocument.is_active.is_(True),
        )
        .first()
    )
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Builder document not found"
        )
    return doc
