"""Trigger CRUD, fire, and run history endpoints.

Routes are mounted at /api/v2/triggers (registered in router.py).

Authentication model:
  - CRUD endpoints (GET, POST, PATCH, DELETE) require CurrentUser + CurrentOrg
    via standard API key auth (request.state populated by AuthMiddleware).
  - The /fire endpoint is per-trigger secret authenticated. No org API key
    is needed — callers supply the trigger_secret via Authorization: Bearer
    header or request body.
  - All trigger paths are in PUBLIC_ENDPOINTS_PREFIX in auth_middleware.py so
    the global API key middleware skips them. The CRUD endpoints still enforce
    auth via dependency injection (raise 401 if no user in request.state).
"""

import hashlib
import logging
import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import and_, desc, false, or_

from app.api.deps import (
    CurrentOrg,
    CurrentUser,
    DBSession,
    OptionalRequireEditor,
    OptionalRequireViewer,
    check_workspace_role,
    enforce_workspace_of,
    workspace_ids_open_to,
)
from app.api.v2._access import (
    ProjectUse,
    builder_document_or_404,
    project_for,
    version_of,
)
from app.api.v2._run_list import (
    LIKE_ESCAPE,
    SEARCH_MAX_LENGTH,
    SOLVER_FILTER_PATTERN,
    RunSortBy,
    SortOrder,
    like_pattern,
    sort_clauses,
)
from app.models.audit_log import AuditAction
from app.models.builder_document import ModelBuilderDocument
from app.models.model_project import ModelProject
from app.models.model_version import ModelVersion
from app.models.optimization_model import ModelExecution
from app.models.organization import Organization
from app.models.trigger import SolveTrigger, TriggerRun, TriggerSchedule
from app.models.user import User
from app.models.workspace import WorkspaceRole
from app.schemas.trigger import (
    TriggerCreate,
    TriggerCreateResponse,
    TriggerFireRequest,
    TriggerFireResponse,
    TriggerResponse,
    TriggerRunResponse,
    TriggerToggleRequest,
    TriggerUpdate,
)
from app.services import schedule_service, trigger_service
from app.services.audit_service import log_action
from app.shared.core.http_errors import CodedHTTPException
from app.shared.core.rate_limiter import check_rate_limit
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.id_generator import generate_id
from app.shared.utils.pagination import PaginatedResponse, create_paginated_response, paginate_query
from app.shared.utils.request_helpers import get_client_ip

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/triggers", tags=["triggers"])


def _get_trigger_or_404(
    db: DBSession,
    trigger_id: str,
    org: Organization,
    user: User | None,
    role: WorkspaceRole = WorkspaceRole.VIEWER,
) -> SolveTrigger:
    """Fetch a trigger owned by the org, behind its own workspace, or raise.

    A trigger carries a ``workspace_id`` of its own, and this checked only the
    organization. So anybody in the organization could read a trigger filed in
    a workspace they are not in, rename it, switch it off, and delete it —
    while the model it fires answered 403 to the same caller. The list already
    filtered by workspace; one direct id did not.

    ``user`` has no default so the next route added cannot inherit that.
    """
    trigger = (
        db.query(SolveTrigger)
        .filter(
            SolveTrigger.id == trigger_id,
            SolveTrigger.organization_id == org.id,
        )
        .first()
    )
    if not trigger:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trigger not found",
        )
    enforce_workspace_of(db, trigger, user, org, role)
    return trigger


def _get_trigger_public(db: DBSession, trigger_id: str) -> SolveTrigger:
    """Fetch a trigger by ID without org scoping (for the public /fire endpoint)."""
    trigger = db.query(SolveTrigger).filter(SolveTrigger.id == trigger_id).first()
    if not trigger:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trigger not found",
        )
    return trigger


def _hash_secret(plaintext: str) -> str:
    """Return SHA-256 hex digest of a plaintext secret."""
    return hashlib.sha256(plaintext.encode()).hexdigest()


def _extract_fire_secret(request: Request, body: TriggerFireRequest) -> str | None:
    """Extract trigger secret from Authorization header or request body.

    Authorization: Bearer <secret> takes priority over body.trigger_secret.
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[len("Bearer ") :].strip()
    return body.trigger_secret


def _refused(refusal: str, run_id: str | None) -> HTTPException:
    """The 422 for a refused fire, with its code when the refusal carries one.

    The body API clients read is unchanged: ``detail`` stays ``{"error",
    "run_id"}``. The code and its params ride beside it, so the trigger page can
    say the refusal in the reader's language. ``run_id`` is None when nothing
    was recorded (a rerun or a Run now refused before creating a run).
    """
    detail = {"error": str(refusal), "run_id": run_id}
    if isinstance(refusal, trigger_service.FireRefusal):
        return CodedHTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail,
            code=refusal.code,
            params=refusal.params,
        )
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


def _reject_unknown_solver(name: str | None) -> None:
    """Refuse a trigger solver this server cannot run, before it is saved."""
    refusal = trigger_service.unknown_solver_refusal(name)
    if refusal is not None:
        raise CodedHTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(refusal),
            code=refusal.code,
            params=refusal.params,
        )


def _mask_secret(value: str | None, length: int = 8) -> str | None:
    """Return a masked prefix of a secret, or None if absent."""
    if not value:
        return None
    return value[:length] + "..."


def _reject_undeliverable_webhook(url: str) -> None:
    """Refuse a webhook address the delivery step will never call.

    ``deliver_webhook`` drops the payload when the host resolves to a private,
    loopback, link-local or reserved address. That check only ran once the run
    was already over: the form took ``http://192.168.1.20/hook``, the run said
    "completed", and the result went nowhere with nothing said. This is the same
    rule applied where the person can still fix it.

    A hostname that does not resolve is NOT refused here. It may resolve by the
    time the trigger fires, and a form that rejects a webhook because DNS was
    down for a moment would be worse than the problem.
    """
    from app.shared.utils.validators import blocked_url_target  # noqa: PLC0415

    blocked = blocked_url_target(url)
    if blocked is None:
        return
    raise CodedHTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=(
            f"This webhook address cannot be reached from the server: it resolves to "
            f"{blocked}, a private, loopback or link-local address. Use a public URL."
        ),
        code="trigger.webhook_url_unreachable",
        params={"address": blocked},
    )


def _workspace_of_new_trigger(
    db: DBSession,
    org: Organization,
    user: User,
    project: ModelProject | None,
    asked: str | None,
) -> str | None:
    """The workspace a new trigger is filed in.

    A model filed in a workspace files its triggers there too: a trigger shows
    the results of its model, so it cannot be open to more people. A builder
    document has no workspace, and a project may have none. Those accept the one
    the caller asks for, if they are an editor of it.
    """
    if project is not None and project.workspace_id:
        if asked and asked != project.workspace_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "This model is filed in another workspace. Leave workspace_id out: "
                    "a trigger takes the workspace of its model."
                ),
            )
        return project.workspace_id
    if not asked:
        return None
    check_workspace_role(db, user, org, asked, WorkspaceRole.EDITOR)
    return asked


def _model_names(db: DBSession, triggers: list[SolveTrigger]) -> dict[str, str]:
    """Map trigger id to the name of the model it fires.

    Two queries for the whole page, one per kind of source. Asking row by row
    turned a list of 50 triggers into 50 round trips.
    """
    project_ids = {t.model_project_id for t in triggers if t.model_project_id}
    document_ids = {t.document_id for t in triggers if t.document_id}
    names: dict[str, str] = {}
    if project_ids:
        rows = (
            db.query(ModelProject.id, ModelProject.name)
            .filter(ModelProject.id.in_(project_ids))
            .all()
        )
        names.update({row.id: row.name for row in rows})
    if document_ids:
        rows = (
            db.query(ModelBuilderDocument.id, ModelBuilderDocument.name)
            .filter(ModelBuilderDocument.id.in_(document_ids))
            .all()
        )
        names.update({row.id: row.name for row in rows})
    return {
        t.id: names[key]
        for t in triggers
        if (key := t.model_project_id or t.document_id) and key in names
    }


def _scheduled_trigger_ids(db: DBSession, triggers: list[SolveTrigger]) -> set[str]:
    """Return which of these triggers have an enabled cron schedule, in one query.

    The list page used to call GET /triggers/<id>/schedule per row. Every
    unscheduled trigger answered 404, which is the normal answer and still
    printed an error in the browser console.

    A disabled schedule counts as no schedule here, because that is what the
    badge in the list has always meant.
    """
    if not triggers:
        return set()
    rows = (
        db.query(TriggerSchedule.trigger_id)
        .filter(
            TriggerSchedule.trigger_id.in_([t.id for t in triggers]),
            TriggerSchedule.is_enabled.is_(True),
        )
        .all()
    )
    return {row.trigger_id for row in rows}


def _trigger_to_response(
    trigger: SolveTrigger,
    model_name: str | None = None,
    has_active_schedule: bool = False,
) -> dict[str, Any]:
    """Build response dict with masked secret prefixes."""
    return {
        "id": trigger.id,
        "organization_id": trigger.organization_id,
        "created_by": trigger.created_by,
        "name": trigger.name,
        "description": trigger.description,
        "source": trigger.trigger_source,
        "document_id": trigger.document_id,
        "version_id": trigger.version_id,
        "model_project_id": trigger.model_project_id,
        "model_project_version_id": trigger.model_project_version_id,
        "model_name": model_name,
        "has_active_schedule": has_active_schedule,
        "trigger_secret_prefix": _mask_secret(trigger.trigger_secret),
        "override_schema": trigger.override_schema,
        "solver_name": trigger.solver_name,
        "webhook_url": trigger.webhook_url,
        "webhook_secret_prefix": _mask_secret(trigger.webhook_secret),
        "workspace_id": trigger.workspace_id,
        "is_enabled": trigger.is_enabled,
        "total_runs": trigger.total_runs,
        "last_fired_at": trigger.last_fired_at,
        "created_at": trigger.created_at,
        "updated_at": trigger.updated_at,
    }


@router.post(
    "/",
    response_model=TriggerCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new solve trigger",
)
def create_trigger(
    body: TriggerCreate,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _ws: OptionalRequireEditor = None,
) -> dict[str, Any]:
    """Create an HTTP event trigger pinned to a specific model version.

    The plaintext trigger_secret is returned ONCE in this response.
    Store it securely — it will not be retrievable again.

    If the pinned version is unnamed, it is automatically promoted to
    a named version to protect it from the retention pruning policy.
    """
    # A studio project pins a committed ModelProjectVersion; a builder document
    # pins a version snapshot. The schema guarantees exactly one pair arrived, so
    # each branch only has to prove the pair is this org's and that it holds.
    project = (
        project_for(db, body.model_project_id, org, user, ProjectUse.EDIT, load_draft=False)
        if body.model_project_id
        else None
    )
    workspace_id = _workspace_of_new_trigger(db, org, user, project, body.workspace_id)
    # Only what was checked here is stored: the version is what fires, and nobody
    # asks again whose it is.
    if project is not None:
        pinned = {
            "model_project_id": project.id,
            "model_project_version_id": version_of(db, project, body.model_project_version_id).id,
        }
    else:
        doc = builder_document_or_404(db, body.document_id, org.id)

        # Verify the version belongs to the document
        version = (
            db.query(ModelVersion)
            .filter(
                ModelVersion.id == body.version_id,
                ModelVersion.document_id == body.document_id,
                ModelVersion.organization_id == org.id,
            )
            .first()
        )
        if not version:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Model version not found",
            )

        # Auto-promote unnamed versions to named to protect from pruning
        if not version.is_named:
            version.is_named = True
            version.version_name = f"Pinned for trigger: {body.name}"
            db.flush()

        # Backfill model_json if version was created before the model_json column existed
        if version.model_json is None and doc.model_json is not None:
            version.model_json = doc.model_json
            db.flush()

        pinned = {"document_id": doc.id, "version_id": version.id}

    plaintext_secret = secrets.token_hex(32)
    secret_hash = _hash_secret(plaintext_secret)

    # Convert HttpUrl to string for storage
    webhook_url_str = str(body.webhook_url)
    _reject_undeliverable_webhook(webhook_url_str)
    _reject_unknown_solver(body.solver_name)

    now = utcnow()
    override_schema_data = (
        [f.model_dump() for f in body.override_schema] if body.override_schema else None
    )

    trigger = SolveTrigger(
        id=generate_id("trg_"),
        organization_id=org.id,
        created_by=user.id,
        name=body.name,
        description=body.description,
        **pinned,
        trigger_secret=secret_hash,
        override_schema=override_schema_data,
        solver_name=body.solver_name,
        webhook_url=webhook_url_str,
        webhook_secret=body.webhook_secret,
        workspace_id=workspace_id,
        is_enabled=True,
        total_runs=0,
        last_fired_at=None,
        created_at=now,
        updated_at=now,
    )
    db.add(trigger)
    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.TRIGGER_CREATE,
        target_type="trigger",
        target_id=trigger.id,
        target_name=body.name,
    )
    db.commit()
    db.refresh(trigger)

    logger.info("Created trigger %s for org %s", trigger.id, org.id)

    response_data = _trigger_to_response(trigger, _model_names(db, [trigger]).get(trigger.id))
    response_data["trigger_secret"] = plaintext_secret
    return response_data


@router.get(
    "/",
    response_model=list[TriggerResponse],
    summary="List triggers for the current organization",
)
def list_triggers(
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    document_id: str | None = Query(default=None, description="Filter by document ID"),
    _ws: OptionalRequireViewer = None,
) -> list[dict[str, Any]]:
    """Return all triggers for the current organization, newest first.

    Optionally filter by document_id.
    """
    query = db.query(SolveTrigger).filter(SolveTrigger.organization_id == org.id)
    # A list cannot ask the wall one row at a time, so it drops every trigger
    # filed in a workspace this caller is not in. Without this the list named
    # them, and the page linked to a detail view that answers 403.
    open_ids = workspace_ids_open_to(db, user, org)
    if open_ids is not None:
        query = query.filter(
            or_(
                SolveTrigger.workspace_id.is_(None),
                SolveTrigger.workspace_id.in_(open_ids) if open_ids else false(),
            )
        )
    if document_id:
        query = query.filter(SolveTrigger.document_id == document_id)

    triggers = query.order_by(desc(SolveTrigger.created_at)).all()
    names = _model_names(db, triggers)
    scheduled = _scheduled_trigger_ids(db, triggers)
    return [_trigger_to_response(t, names.get(t.id), t.id in scheduled) for t in triggers]


@router.get(
    "/{trigger_id}",
    response_model=TriggerResponse,
    summary="Get a single trigger",
)
def get_trigger(
    trigger_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _ws: OptionalRequireViewer = None,
) -> dict[str, Any]:
    """Return a single trigger by ID (must belong to current organization)."""
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.VIEWER)
    return _trigger_to_response(
        trigger,
        _model_names(db, [trigger]).get(trigger.id),
        trigger.id in _scheduled_trigger_ids(db, [trigger]),
    )


@router.patch(
    "/{trigger_id}",
    response_model=TriggerResponse,
    summary="Partially update a trigger",
)
def update_trigger(
    trigger_id: str,
    body: TriggerUpdate,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _ws: OptionalRequireEditor = None,
) -> dict[str, Any]:
    """Partially update a trigger. version_id is NOT updatable."""
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.EDITOR)

    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if field == "version_id":
            # Silently skip — version_id is immutable after creation
            continue
        if field == "webhook_url" and value is not None:
            value = str(value)
            _reject_undeliverable_webhook(value)
        if field == "solver_name":
            # None is allowed: it goes back to the pinned version's own solver.
            _reject_unknown_solver(value)
        if field == "override_schema" and value is not None:
            value = [f.model_dump() if hasattr(f, "model_dump") else f for f in value]
        setattr(trigger, field, value)

    trigger.updated_at = utcnow()
    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.TRIGGER_UPDATE,
        target_type="trigger",
        target_id=trigger.id,
        target_name=trigger.name,
    )
    db.commit()
    db.refresh(trigger)
    return _trigger_to_response(
        trigger,
        _model_names(db, [trigger]).get(trigger.id),
        trigger.id in _scheduled_trigger_ids(db, [trigger]),
    )


@router.delete(
    "/{trigger_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a trigger",
)
def delete_trigger(
    trigger_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _ws: OptionalRequireEditor = None,
) -> None:
    """Hard-delete a trigger and all its runs (via CASCADE)."""
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.EDITOR)
    # The schedule itself goes by cascade; its Beat entry has no foreign key and
    # would keep firing for a trigger that no longer exists.
    schedule = schedule_service.get_schedule_by_trigger(db, trigger.id)
    if schedule is not None:
        schedule_service.delete_schedule(db, schedule)
    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.TRIGGER_DELETE,
        target_type="trigger",
        target_id=trigger.id,
        target_name=trigger.name,
    )
    db.delete(trigger)
    db.commit()
    logger.info("Deleted trigger %s", trigger_id)


@router.post(
    "/{trigger_id}/toggle",
    response_model=TriggerResponse,
    summary="Enable or disable a trigger",
)
def toggle_trigger(
    trigger_id: str,
    body: TriggerToggleRequest,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _ws: OptionalRequireEditor = None,
) -> dict[str, Any]:
    """Set is_enabled for a trigger."""
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.EDITOR)
    trigger.is_enabled = body.enabled
    trigger.updated_at = utcnow()
    db.commit()
    db.refresh(trigger)
    logger.info("Trigger %s toggled to enabled=%s", trigger_id, body.enabled)
    return _trigger_to_response(
        trigger,
        _model_names(db, [trigger]).get(trigger.id),
        trigger.id in _scheduled_trigger_ids(db, [trigger]),
    )


@router.post(
    "/{trigger_id}/fire",
    response_model=TriggerFireResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Fire a trigger (per-trigger secret auth)",
)
def fire_trigger(
    trigger_id: str,
    body: TriggerFireRequest,
    request: Request,
    db: DBSession,
) -> dict[str, Any]:
    """Fire a trigger to initiate an async solve run.

    Authentication is via per-trigger secret (NOT an org API key):
    - Preferred: ``Authorization: Bearer <trigger_secret>`` header
    - Alternative: ``trigger_secret`` field in the request body

    Returns 202 with a run_id immediately. The solve is processed
    asynchronously by Celery. Poll GET /triggers/{id}/runs/{run_id} for status.

    Error responses:
    - 401: Missing or invalid trigger secret
    - 404: Trigger not found
    - 409: Trigger is disabled
    - 422: Override validation failed, or the model names a solver this server
      does not have (run still created with validation_failed status). The body
      carries a ``code`` beside ``detail``.
    """
    # A per-address limit before any lookup, so guessing costs the guesser. The
    # trigger's own budget is charged only after the secret matches: charged
    # first, anyone who saw the fire URL could spend its 500 a day with a wrong
    # secret and lock the real integration out until midnight.
    allowed, rate_info = check_rate_limit(
        f"trigger_fire_ip:{get_client_ip(request)}",
        limit_per_minute=30,
        limit_per_day=2000,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=rate_info)

    trigger = _get_trigger_public(db, trigger_id)

    # Extract secret from header or body
    provided_secret = _extract_fire_secret(request, body)

    if not provided_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Trigger secret required. Provide via Authorization: Bearer header"
                " or body.trigger_secret"
            ),
        )

    # Compare using constant-time comparison to prevent timing attacks
    expected_hash = trigger.trigger_secret
    provided_hash = _hash_secret(provided_secret)
    if not secrets.compare_digest(expected_hash, provided_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid trigger secret",
        )

    allowed, rate_info = check_rate_limit(
        f"trigger_fire:{trigger_id}",
        limit_per_minute=10,
        limit_per_day=500,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=rate_info)

    if not trigger_service.owner_is_active(db, trigger):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The organization or user that owns this trigger is deactivated.",
        )

    if not trigger.is_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Trigger is disabled",
        )

    # Audit log: attribute fire to trigger creator (no user in request context)
    log_action(
        db=db,
        organization_id=trigger.organization_id,
        actor=None,
        action=AuditAction.TRIGGER_FIRE,
        target_type="trigger",
        target_id=trigger.id,
        target_name=trigger.name,
        actor_id_override=trigger.created_by,
        actor_name_override="trigger_system",
    )

    # Fire trigger (validate overrides, create run, queue Celery task)
    run, error = trigger_service.fire_trigger(db, trigger, body.override_data)
    db.commit()

    if error:
        # Validation failure — run was created with status=validation_failed
        raise _refused(error, run.id)

    return {"run_id": run.id, "status": run.status}


@router.post(
    "/{trigger_id}/run",
    response_model=TriggerFireResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Run a trigger once, as the signed-in user",
)
def run_now(
    trigger_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
) -> dict[str, Any]:
    """Queue one run with the trigger's own settings and override defaults.

    The "Run now" button on the trigger page. It authenticates like the rest of
    the page, never with the trigger secret: the page does not hold the secret,
    and asking a person to paste it to test their own trigger would put it in
    the browser.

    A refused input answers 422 and records nothing. ``/fire`` records a refused
    call as a run because its caller is a remote system and the owner needs to
    see it. Here the person is looking at the answer.

    It counts against the same per-trigger budget as ``/fire``.
    """
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.SOLVER)

    if not trigger.is_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Trigger is disabled")
    if not trigger_service.owner_is_active(db, trigger):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The organization or user that owns this trigger is deactivated.",
        )

    refusal = trigger_service.check_fire(db, trigger, None)
    if refusal is not None:
        raise _refused(refusal, None)

    allowed, rate_info = check_rate_limit(
        f"trigger_fire:{trigger_id}",
        limit_per_minute=10,
        limit_per_day=500,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=rate_info)

    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.TRIGGER_FIRE,
        target_type="trigger",
        target_id=trigger.id,
        target_name=trigger.name,
    )
    run, error = trigger_service.fire_trigger(db, trigger, None)
    run.source = "app"
    db.commit()

    if error:
        # check_fire passed a moment ago, so this is not expected. If it
        # happens, the refused run is committed like any other.
        raise _refused(error, run.id)

    logger.info("Run now queued for trigger %s by user %s", trigger_id, user.id)
    return {"run_id": run.id, "status": run.status}


@router.get(
    "/{trigger_id}/runs",
    response_model=PaginatedResponse[TriggerRunResponse],
    summary="List run history for a trigger",
)
def list_runs(
    trigger_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    solver: str | None = Query(
        default=None,
        pattern=SOLVER_FILTER_PATTERN,
        description="Only the runs this solver solved, e.g. 'jaos'.",
    ),
    q: str | None = Query(
        default=None,
        max_length=SEARCH_MAX_LENGTH,
        description="Text in the run id or in the id of the execution it produced.",
    ),
    sort_by: RunSortBy = Query(
        default="created_at",
        description="created_at, execution_time_ms (duration) or objective_value.",
    ),
    order: SortOrder = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Return paginated run history for a trigger, newest first by default.

    Each run carries the solver and the objective of the execution it produced.
    Filter by that solver, search the run and execution ids, and sort by date,
    duration or objective. Runs with no duration or no objective sort last.
    """
    _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.VIEWER)

    # The solver and the objective live on the run's execution. An outer join,
    # because a refused or skipped run has none. The join is scoped to the
    # organization like the runs are, and at most one execution matches an id.
    query = (
        db.query(TriggerRun, ModelExecution.solver_name, ModelExecution.objective_value)
        .outerjoin(
            ModelExecution,
            and_(
                ModelExecution.id == TriggerRun.execution_id,
                ModelExecution.organization_id == TriggerRun.organization_id,
            ),
        )
        .filter(
            TriggerRun.trigger_id == trigger_id,
            TriggerRun.organization_id == org.id,
        )
    )
    if solver:
        query = query.filter(ModelExecution.solver_name == solver)
    term = (q or "").strip()
    if term:
        like = like_pattern(term)
        query = query.filter(
            or_(
                TriggerRun.id.ilike(like, escape=LIKE_ESCAPE),
                TriggerRun.execution_id.ilike(like, escape=LIKE_ESCAPE),
            )
        )
    if sort_by == "created_at":
        created = TriggerRun.created_at
        query = query.order_by(created.asc() if order == "asc" else desc(created))
    else:
        column = (
            TriggerRun.execution_time_ms
            if sort_by == "execution_time_ms"
            else ModelExecution.objective_value
        )
        query = query.order_by(*sort_clauses(column, order, TriggerRun.created_at, TriggerRun.id))

    rows, total = paginate_query(query, page=page, page_size=page_size)
    items = [
        _run_response(run, solver_name, objective_value)
        for run, solver_name, objective_value in rows
    ]
    return create_paginated_response(items, total, page, page_size)


def _run_response(
    run: TriggerRun, solver_name: str | None, objective_value: float | None
) -> TriggerRunResponse:
    """A run, with the solver and objective of the execution it produced."""
    response = TriggerRunResponse.model_validate(run)
    response.solver_name = solver_name
    response.objective_value = objective_value
    return response


@router.get(
    "/{trigger_id}/runs/{run_id}",
    response_model=TriggerRunResponse,
    summary="Get a single run with full result and override data",
)
def get_run(
    trigger_id: str,
    run_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
) -> TriggerRunResponse:
    """Return full details for a single run including result_data and override_data."""
    _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.VIEWER)

    run = (
        db.query(TriggerRun)
        .filter(
            TriggerRun.id == run_id,
            TriggerRun.trigger_id == trigger_id,
            TriggerRun.organization_id == org.id,
        )
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    # The same solver and objective the history shows for this run.
    facts = None
    if run.execution_id:
        facts = (
            db.query(ModelExecution.solver_name, ModelExecution.objective_value)
            .filter(
                ModelExecution.id == run.execution_id,
                ModelExecution.organization_id == org.id,
            )
            .first()
        )
    return _run_response(run, *(facts or (None, None)))


@router.post(
    "/{trigger_id}/runs/{run_id}/rerun",
    response_model=TriggerFireResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-fire a trigger using original run's override data",
)
def rerun(
    trigger_id: str,
    run_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
) -> dict[str, Any]:
    """Queue a new run using the override_data from a previous run.

    Authentication is via org API key (user already authenticated). No trigger
    secret is required since the user is already authenticated via the org.
    """
    trigger = _get_trigger_or_404(db, trigger_id, org, user, WorkspaceRole.SOLVER)

    original_run = (
        db.query(TriggerRun)
        .filter(
            TriggerRun.id == run_id,
            TriggerRun.trigger_id == trigger_id,
            TriggerRun.organization_id == org.id,
        )
        .first()
    )
    if not original_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    if not trigger.is_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Trigger is disabled",
        )

    # A run whose input was refused is refused again, and each click used to
    # record one more refused run. Checked first, so a refusal records nothing.
    # The same input can pass later, after an edit to the schema or the solver.
    refusal = trigger_service.check_fire(db, trigger, original_run.override_data)
    if refusal is not None:
        raise _refused(refusal, None)

    # Reuse original override_data (skip trigger_secret validation)
    run, error = trigger_service.fire_trigger(db, trigger, original_run.override_data)
    # The model documents "rerun" as the value this endpoint writes, and nothing
    # ever wrote it: every rerun was stored as a manual fire, so the run history
    # could not tell a rerun from someone pressing Fire. `cron_fire_task` stamps
    # its own the same way, right after firing.
    run.source = "rerun"
    # `fire_trigger` flushes and leaves the commit here, and `get_db` closes the
    # session without one. Without this line the new run, the bumped counters
    # and the queued solve were all rolled back on the way out, while the
    # response still handed back a run id and status="pending". Every rerun
    # reported success and did nothing.
    db.commit()

    if error:
        raise _refused(error, run.id)

    logger.info(
        "Rerun queued for trigger %s by user %s (original run: %s)",
        trigger_id,
        user.id,
        run_id,
    )
    return {"run_id": run.id, "status": run.status}
