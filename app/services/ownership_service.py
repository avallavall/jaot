"""Who owns an organization, and how it changes hands.

``Organization.owner_user_id`` is the only ownership signal. The owner creates
and deletes workspaces and reads the organization's audit log, so an
organization that loses its owner cannot be managed by anybody in it. Two places
could do that: an owner deleting their account, and nothing that let them hand
the organization over first.

Nothing here commits.
"""

from fastapi import status
from sqlalchemy.orm import Session

from app.models.audit_log import AuditAction
from app.models.organization import Organization
from app.models.user import User
from app.services.audit_service import log_action
from app.services.team_notifications import notify_ownership_received
from app.shared.core.http_errors import CodedHTTPException


def lock_organization(db: Session, organization_id: str) -> Organization | None:
    """Read the organization row and hold it until the transaction ends.

    A transfer and an account deletion decide on the same field. Without the
    lock, both could read "I am the owner" and leave the organization with an
    owner who no longer exists.
    """
    return (
        db.query(Organization)
        .filter(Organization.id == organization_id)
        .populate_existing()
        .with_for_update()
        .first()
    )


def possible_owners(db: Session, organization: Organization) -> list[User]:
    """The active accounts the owner can hand the organization to."""
    return (
        db.query(User)
        .filter(
            User.organization_id == organization.id,
            User.id != organization.owner_user_id,
            User.is_active.is_(True),
        )
        .order_by(User.name, User.id)
        .all()
    )


def transfer_ownership(
    db: Session, organization_id: str, actor: User, new_owner_id: str
) -> tuple[Organization, User]:
    """Make another member the owner. The old owner stays as a member."""
    organization = lock_organization(db, organization_id)
    if organization is None or organization.owner_user_id != actor.id:
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the organization owner can transfer it.",
            code="organization.not_owner",
        )

    new_owner = next((u for u in possible_owners(db, organization) if u.id == new_owner_id), None)
    if new_owner is None:
        raise CodedHTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No other active member of this organization has that id.",
            code="organization.member_not_found",
        )

    organization.owner_user_id = new_owner.id
    log_action(
        db=db,
        organization_id=organization.id,
        actor=actor,
        action=AuditAction.OWNERSHIP_TRANSFER,
        target_type="user",
        target_id=new_owner.id,
        target_name=new_owner.name,
        before_state={"owner_user_id": actor.id},
        after_state={"owner_user_id": new_owner.id},
    )
    notify_ownership_received(db, organization, new_owner, actor)
    return organization, new_owner


def refuse_to_orphan_organization(db: Session, user: User) -> None:
    """Refuse to delete an owner while somebody active would stay behind.

    With nobody else active there is nobody to hand it to, so the deletion goes
    ahead: erasure is the person's right.
    """
    organization = lock_organization(db, user.organization_id)
    if organization is None or organization.owner_user_id != user.id:
        return
    if possible_owners(db, organization):
        raise CodedHTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "You own this organization and other people use it. Transfer it to "
                "one of them before you delete your account."
            ),
            code="account.transfer_ownership_first",
        )
