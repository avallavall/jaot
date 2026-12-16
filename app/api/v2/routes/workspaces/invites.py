"""Workspace invite endpoints.

Routes:
  POST   /{workspace_id}/invites/email   Create email invite (admin only)
  POST   /{workspace_id}/invites/link    Create shareable link invite (admin only)
  POST   /invites/preview                What an invite leads to, before joining
  POST   /invites/accept                 Accept invite via token (authenticated user)
  GET    /{workspace_id}/invites         List pending invites (admin only)
  DELETE /{workspace_id}/invites/{id}   Revoke invite (admin only)

Token security:
  - secrets.token_urlsafe(32) generates the plaintext token
  - SHA-256 hash is stored in token_hash
  - Accept endpoint re-hashes provided token for comparison
  - Email invites are single-use (accepted_at checked)
  - Link invites are multi-use but idempotent per user
"""

import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentOrg, CurrentUser, DBSession, RequireAdmin
from app.api.v2.routes.workspaces._common import get_workspace_or_404
from app.models.audit_log import AuditAction
from app.models.organization import Organization
from app.models.workspace import InviteMethod, Workspace, WorkspaceInvite, WorkspaceMember
from app.schemas.workspace import (
    EmailInviteCreate,
    InviteAccept,
    InviteAcceptResponse,
    InvitePreviewResponse,
    InviteResponse,
    LinkInviteCreate,
    LinkInviteResponse,
)
from app.services.audit_service import log_action
from app.services.team_notifications import notify_invited
from app.services.workspace_invite_service import (
    add_member_from_invite,
    find_redeemable_invite,
    hash_invite_token,
    refuse_if_removed_since,
    refuse_other_email,
    refuse_other_organization,
)
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.id_generator import generate_id

logger = logging.getLogger(__name__)

# Main router: workspace-scoped invite endpoints (mounted at /{workspace_id}/invites/)
router = APIRouter()

# Accept-only router: flat accept endpoint (mounted at /invites/ for /invites/accept)
accept_router = APIRouter()

_INVITE_EXPIRY_DAYS = 7


def _invite_to_response(invite: WorkspaceInvite) -> InviteResponse:
    """Build InviteResponse from ORM object."""
    return InviteResponse(
        id=invite.id,
        workspace_id=invite.workspace_id,
        role=invite.role,
        method=invite.method,
        invitee_email=invite.invitee_email,
        created_at=invite.created_at,
        expires_at=invite.expires_at,
        is_revoked=invite.is_revoked,
    )


# POST /{workspace_id}/invites/email — Create email invite


@router.post(
    "/email",
    response_model=InviteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an email invite (admin only)",
)
def create_email_invite(
    workspace_id: str,
    body: EmailInviteCreate,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _admin: RequireAdmin,
) -> InviteResponse:
    """Create a single-use email invite for the specified address and send it.

    A 7-day expiry is set. The token is hashed and stored; the plaintext
    travels only in the email, as the link to the join page.
    """
    # Tenancy guard (cross-tenant IDOR): RequireAdmin's owner-shortcut does
    # not check the workspace's org — resolve it against org.id first.
    workspace = get_workspace_or_404(db, workspace_id, org.id)

    plaintext = secrets.token_urlsafe(32)
    token_hash = hash_invite_token(plaintext)
    now = utcnow()
    expires_at = now + timedelta(days=_INVITE_EXPIRY_DAYS)

    invite = WorkspaceInvite(
        id=generate_id("inv_"),
        workspace_id=workspace_id,
        organization_id=org.id,
        role=body.role,
        method=InviteMethod.EMAIL.value,
        invitee_email=str(body.email),
        token_hash=token_hash,
        created_by=user.id,
        created_at=now,
        expires_at=expires_at,
        accepted_at=None,
        accepted_by=None,
        is_revoked=False,
    )
    db.add(invite)

    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.MEMBER_INVITE,
        workspace_id=workspace_id,
        target_type="user",
        target_id=None,
        target_name=str(body.email),
        metadata={"method": "email", "role": body.role, "invite_id": invite.id},
    )
    notify_invited(db, workspace, invite, user)

    db.commit()
    db.refresh(invite)

    # The invite used to go nowhere: nothing sent it, the response does not
    # carry the token, and the only copy of it was this log line, readable by
    # anyone with access to the logs. The link is emailed now. It reaches the
    # log only on an instance with DEBUG on and no working mail server (see
    # send_link_email).
    _send_invite_email(db, str(body.email), plaintext, workspace.name, user.locale)
    logger.info(
        "Email invite created: workspace=%s role=%s invite_id=%s",
        workspace_id,
        body.role,
        invite.id,
    )

    return _invite_to_response(invite)


def _send_invite_email(
    db: DBSession, to: str, token: str, workspace_name: str, locale: str | None
) -> None:
    """Email the join link. Best effort: the invite exists either way."""
    from app.config import settings  # noqa: PLC0415
    from app.services import email_layout  # noqa: PLC0415
    from app.services.email_service import send_link_email  # noqa: PLC0415

    join_url = f"{settings.FRONTEND_URL}/join/{token}"
    try:
        subject, html = email_layout.workspace_invite(join_url, workspace_name, locale)
    except Exception:
        logger.warning("The workspace invite email could not be built", exc_info=True)
        return
    send_link_email(
        to=to, subject=subject, html=html, link=join_url, purpose="workspace invite", db=db
    )


# POST /{workspace_id}/invites/link — Create shareable link invite


@router.post(
    "/link",
    response_model=LinkInviteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a shareable link invite (admin only)",
)
def create_link_invite(
    workspace_id: str,
    body: LinkInviteCreate,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _admin: RequireAdmin,
) -> LinkInviteResponse:
    """Create a shareable link invite.

    The plaintext token is embedded in the returned invite_url (path: /join/{token}).
    Multiple users can accept the same link; each acceptance is idempotent per user.
    """
    # Tenancy guard (cross-tenant IDOR): RequireAdmin's owner-shortcut does
    # not check the workspace's org — resolve it against org.id first.
    get_workspace_or_404(db, workspace_id, org.id)

    plaintext = secrets.token_urlsafe(32)
    token_hash = hash_invite_token(plaintext)
    now = utcnow()
    expires_at = now + timedelta(days=_INVITE_EXPIRY_DAYS)

    invite = WorkspaceInvite(
        id=generate_id("inv_"),
        workspace_id=workspace_id,
        organization_id=org.id,
        role=body.role,
        method=InviteMethod.LINK.value,
        invitee_email=None,
        token_hash=token_hash,
        created_by=user.id,
        created_at=now,
        expires_at=expires_at,
        accepted_at=None,
        accepted_by=None,
        is_revoked=False,
    )
    db.add(invite)

    log_action(
        db=db,
        organization_id=org.id,
        actor=user,
        action=AuditAction.MEMBER_INVITE,
        workspace_id=workspace_id,
        target_type="invite",
        target_id=invite.id,
        target_name=f"link:{body.role}",
        metadata={"method": "link", "role": body.role, "invite_id": invite.id},
    )

    db.commit()
    db.refresh(invite)
    logger.info(
        "Link invite created: workspace=%s role=%s invite_id=%s",
        workspace_id,
        body.role,
        invite.id,
    )

    return LinkInviteResponse(
        invite_url=f"/join/{plaintext}",
        expires_at=expires_at,
    )


def _membership(db: DBSession, workspace_id: str, user_id: str) -> WorkspaceMember | None:
    return (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
        .first()
    )


# POST, not GET: the token is a credential, and a query string ends up in access
# logs. Flat path only: the caller has a token, not a workspace id.
@accept_router.post(
    "/preview",
    response_model=InvitePreviewResponse,
    summary="See what an invite leads to before joining",
)
def preview_invite(
    body: InviteAccept,
    db: DBSession,
    user: CurrentUser,
) -> InvitePreviewResponse:
    """Say which workspace and role an invite gives, without using it.

    Refuses an invite for the same reasons accepting it would, so a person who
    sees the question can answer it. Nothing is written.
    """
    invite = find_redeemable_invite(db, body.token)
    refuse_other_email(invite, user.email)
    refuse_other_organization(invite, user)

    member = _membership(db, invite.workspace_id, user.id)
    if member is None:
        refuse_if_removed_since(db, invite, user.id)

    workspace_name, organization_name = (
        db.query(Workspace.name, Organization.name)
        .join(Organization, Organization.id == Workspace.organization_id)
        .filter(Workspace.id == invite.workspace_id)
        .one()
    )
    return InvitePreviewResponse(
        workspace_id=invite.workspace_id,
        workspace_name=workspace_name,
        organization_name=organization_name,
        role=member.role if member else invite.role,
        already_member=member is not None,
    )


# POST /invites/accept — Accept invite (authenticated user required)
# Registered on BOTH router (for /{workspace_id}/invites/accept) and
# accept_router (for flat /invites/accept). accept_router is mounted at
# /invites/ so the full path becomes /workspaces/invites/accept.


@router.post(
    "/accept",
    response_model=InviteAcceptResponse,
    status_code=status.HTTP_200_OK,
    summary="Accept a workspace invite token",
)
@accept_router.post(
    "/accept",
    response_model=InviteAcceptResponse,
    status_code=status.HTTP_200_OK,
    summary="Accept a workspace invite token",
    include_in_schema=False,  # avoid duplicate in OpenAPI docs
)
def accept_invite(
    body: InviteAccept,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
) -> InviteAcceptResponse:
    """Accept an invite token and join the workspace.

    The token is hashed and compared against stored token_hash entries.
    Email invites are single-use; link invites are multi-use but idempotent
    (second call by the same user is a no-op).

    The user must already be authenticated (signed up and logged in). A person
    with no account creates one from the invite link instead: signup with an
    ``invite_token`` puts the account in the inviting organization and redeems
    the invite in the same request.
    """
    invite = find_redeemable_invite(db, body.token)
    refuse_other_email(invite, user.email)

    refuse_other_organization(invite, user)

    # Link invite: idempotent — check if user is already a member
    existing = _membership(db, invite.workspace_id, user.id)
    if existing:
        return InviteAcceptResponse(
            message="You are already a member of this workspace",
            workspace_id=invite.workspace_id,
            role=existing.role,
            already_member=True,
        )

    refuse_if_removed_since(db, invite, user.id)

    # Read before the write below: a rollback expires the row.
    invited_workspace_id = invite.workspace_id
    try:
        # Writing the notification flushes the membership, so the race below
        # can surface here and not only at the commit.
        add_member_from_invite(db, invite, user)
        db.commit()
    except IntegrityError:
        # Two clicks on the same link at the same moment: both passed the
        # "already a member" read, both inserted, and the second hit
        # uq_workspace_member. That surfaced as a 500 saying "Authentication
        # service error". The row the other one wrote is the answer, so read it
        # back and give the idempotent reply the second click deserved.
        db.rollback()
        existing = _membership(db, invited_workspace_id, user.id)
        if existing is None:
            raise
        return InviteAcceptResponse(
            message="You are already a member of this workspace",
            workspace_id=invited_workspace_id,
            role=existing.role,
            already_member=True,
        )

    logger.info(
        "Invite accepted: user=%s workspace=%s role=%s method=%s",
        user.id,
        invite.workspace_id,
        invite.role,
        invite.method,
    )

    return InviteAcceptResponse(
        message="Successfully joined workspace",
        workspace_id=invite.workspace_id,
        role=invite.role,
    )


# GET /{workspace_id}/invites — List pending invites


@router.get(
    "/",
    response_model=list[InviteResponse],
    summary="List pending invites for workspace (admin only)",
)
def list_invites(
    workspace_id: str,
    db: DBSession,
    org: CurrentOrg,
    _admin: RequireAdmin,
) -> list[InviteResponse]:
    """Return all non-revoked, non-expired invites for the workspace."""
    now = utcnow()
    invites = (
        db.query(WorkspaceInvite)
        .filter(
            WorkspaceInvite.workspace_id == workspace_id,
            WorkspaceInvite.organization_id == org.id,
            WorkspaceInvite.is_revoked.is_(False),
        )
        .all()
    )
    # Filter out expired in Python (avoids datetime comparison issues across DB backends)
    pending = [
        inv
        for inv in invites
        if inv.expires_at > now
        and (inv.method == InviteMethod.LINK.value or inv.accepted_at is None)
    ]
    return [_invite_to_response(inv) for inv in pending]


@router.delete(
    "/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an invite (admin only)",
)
def revoke_invite(
    workspace_id: str,
    invite_id: str,
    db: DBSession,
    user: CurrentUser,
    org: CurrentOrg,
    _admin: RequireAdmin,
) -> None:
    """Mark an invite as revoked. Prevents future acceptance."""
    invite = (
        db.query(WorkspaceInvite)
        .filter(
            WorkspaceInvite.id == invite_id,
            WorkspaceInvite.workspace_id == workspace_id,
            WorkspaceInvite.organization_id == org.id,
        )
        .first()
    )
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite not found",
        )
    if not invite.is_revoked:
        invite.is_revoked = True
        log_action(
            db=db,
            organization_id=org.id,
            actor=user,
            action=AuditAction.INVITE_REVOKE,
            workspace_id=workspace_id,
            target_type="invite",
            target_id=invite.id,
            target_name=invite.invitee_email or f"link:{invite.role}",
            metadata={"method": invite.method, "role": invite.role},
        )
    db.commit()
    logger.info("Revoked invite %s in workspace %s", invite_id, workspace_id)
