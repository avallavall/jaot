"""Bell notifications for what happens to a team.

The bell was empty for team events: somebody lost a role, or a workspace, and
found out from a refusal. Each function writes one row per person told, never
for the person who did it, and commits nothing: the caller commits the event and
its notification together.

The stored English is what API and MCP clients read. The interface renders
``type`` and ``data`` in the reader's language
(``frontend/src/lib/notification-text.ts``).
"""

from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationType
from app.models.organization import Organization
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceInvite, WorkspaceMember
from app.services.notification_service import NotificationService


def _active_user(db: Session, organization_id: str, **by: str) -> User | None:
    """An account of this organization that can still read a notification."""
    return (
        db.query(User)
        .filter_by(organization_id=organization_id, **by)
        .filter(User.is_active.is_(True))
        .first()
    )


def notify_invited(
    db: Session, workspace: Workspace, invite: WorkspaceInvite, actor: User
) -> Notification | None:
    """An email invite reached somebody who already has an account here.

    The link itself stays in the email: only its hash is stored, and a copy in
    this table would undo that.
    """
    if not invite.invitee_email:
        return None
    invitee = _active_user(db, workspace.organization_id, email=invite.invitee_email)
    if invitee is None or invitee.id == actor.id:
        return None
    return NotificationService(db).create_notification(
        user_id=invitee.id,
        organization_id=workspace.organization_id,
        notification_type=NotificationType.WORKSPACE_INVITED,
        title="Workspace Invitation",
        message=(
            f"{actor.name} invited you to the workspace '{workspace.name}' as "
            f"{invite.role}. Open the link in the email to join."
        ),
        data={
            "workspace_id": workspace.id,
            "workspace_name": workspace.name,
            "actor_name": actor.name,
            "role": invite.role,
        },
    )


def notify_joined(db: Session, invite: WorkspaceInvite, member: User) -> Notification | None:
    """Tell the person who made the invite that it was used."""
    inviter = _active_user(db, invite.organization_id, id=invite.created_by)
    workspace = db.query(Workspace).filter(Workspace.id == invite.workspace_id).first()
    if inviter is None or inviter.id == member.id or workspace is None:
        return None
    return NotificationService(db).create_notification(
        user_id=inviter.id,
        organization_id=invite.organization_id,
        notification_type=NotificationType.WORKSPACE_JOINED,
        title="New Workspace Member",
        message=f"{member.name} joined the workspace '{workspace.name}' as {invite.role}.",
        data={
            "workspace_id": workspace.id,
            "workspace_name": workspace.name,
            "member_name": member.name,
            "role": invite.role,
        },
        link=f"/workspace/workspaces/{workspace.id}",
    )


def notify_role_changed(
    db: Session, workspace: Workspace, member: WorkspaceMember, actor: User
) -> Notification:
    """Tell a member which role they hold now."""
    return NotificationService(db).create_notification(
        user_id=member.user_id,
        organization_id=workspace.organization_id,
        notification_type=NotificationType.WORKSPACE_ROLE_CHANGED,
        title="Role Changed",
        message=(
            f"{actor.name} changed your role in the workspace '{workspace.name}' to {member.role}."
        ),
        data={
            "workspace_id": workspace.id,
            "workspace_name": workspace.name,
            "actor_name": actor.name,
            "role": member.role,
        },
        link=f"/workspace/workspaces/{workspace.id}",
    )


def notify_removed(db: Session, workspace: Workspace, user_id: str, actor: User) -> Notification:
    """Tell a member they are no longer in the workspace."""
    return NotificationService(db).create_notification(
        user_id=user_id,
        organization_id=workspace.organization_id,
        notification_type=NotificationType.WORKSPACE_REMOVED,
        title="Removed from Workspace",
        message=f"{actor.name} removed you from the workspace '{workspace.name}'.",
        data={
            "workspace_id": workspace.id,
            "workspace_name": workspace.name,
            "actor_name": actor.name,
        },
    )


def notify_workspace_deleted(db: Session, workspace: Workspace, actor: User) -> int:
    """Tell every other member that the workspace is gone. Returns how many."""
    rows = (
        db.query(WorkspaceMember.user_id)
        .filter(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.organization_id == workspace.organization_id,
            WorkspaceMember.user_id != actor.id,
        )
        .all()
    )
    service = NotificationService(db)
    for row in rows:
        service.create_notification(
            user_id=row.user_id,
            organization_id=workspace.organization_id,
            notification_type=NotificationType.WORKSPACE_DELETED,
            title="Workspace Deleted",
            message=(
                f"{actor.name} deleted the workspace '{workspace.name}'. "
                "Its models are still in your models list."
            ),
            data={
                "workspace_id": workspace.id,
                "workspace_name": workspace.name,
                "actor_name": actor.name,
            },
        )
    return len(rows)


def notify_ownership_received(
    db: Session, organization: Organization, new_owner: User, actor: User
) -> Notification:
    """Tell a member that the organization is theirs now."""
    return NotificationService(db).create_notification(
        user_id=new_owner.id,
        organization_id=organization.id,
        notification_type=NotificationType.OWNERSHIP_RECEIVED,
        title="You Own the Organization",
        message=f"{actor.name} made you the owner of '{organization.name}'.",
        data={"organization_name": organization.name, "actor_name": actor.name},
        link="/workspace/profile",
    )
