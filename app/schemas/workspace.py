"""Pydantic v2 schemas for workspace collaboration API endpoints."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, field_validator

from app.schemas.common import NormalizedEmail

_VALID_ROLES = {"admin", "editor", "solver", "viewer"}


def _validate_role(v: str) -> str:
    if v not in _VALID_ROLES:
        raise ValueError(f"role must be one of: {', '.join(sorted(_VALID_ROLES))}")
    return v


def _validate_name_length(v: str) -> str:
    if len(v) > 255:
        raise ValueError("name must be 255 characters or fewer")
    return v


# Reusable validated field types (Pydantic v2 Annotated pattern). These replace
# the per-schema field_validator boilerplate that previously repeated the same
# role/name checks across five schemas. For optional fields (e.g. PATCH bodies),
# compose with `| None`: the validator only runs on the str branch.
Role = Annotated[str, AfterValidator(_validate_role)]
WorkspaceName = Annotated[str, AfterValidator(_validate_name_length)]


class WorkspaceCreate(BaseModel):
    """Request body for creating a new workspace."""

    name: WorkspaceName
    description: str | None = None


class WorkspaceUpdate(BaseModel):
    """Request body for updating a workspace (PATCH — all fields optional)."""

    name: WorkspaceName | None = None
    description: str | None = None


class MemberRoleUpdate(BaseModel):
    """Request body for updating a workspace member's role."""

    role: Role


class EmailInviteCreate(BaseModel):
    """Request body for creating an email invite."""

    email: NormalizedEmail
    role: Role


class LinkInviteCreate(BaseModel):
    """Request body for creating a shareable link invite."""

    role: Role


class InviteAccept(BaseModel):
    """Request body for accepting an invite via token."""

    token: str


class CreditPoolAllocate(BaseModel):
    """Request body for allocating credits from org balance to a workspace pool."""

    amount: int

    @field_validator("amount")
    @classmethod
    def amount_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("amount must be greater than 0")
        return v


class WorkspaceResponse(BaseModel):
    """Response schema for a workspace."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None = None
    is_active: bool
    created_by: str | None = None
    created_at: datetime
    updated_at: datetime
    member_count: int = 0


class WorkspaceMemberResponse(BaseModel):
    """Response schema for a workspace member."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    user_name: str
    user_email: str
    role: str
    joined_at: datetime
    invited_by: str | None = None
    # The organization owner. The server refuses a role change or a removal for
    # this row, so the page does not offer them.
    is_org_owner: bool = False


class InviteResponse(BaseModel):
    """Response schema for a workspace invite (email or link, without plaintext token)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    role: str
    method: str
    invitee_email: str | None = None
    created_at: datetime
    expires_at: datetime
    is_revoked: bool


class LinkInviteResponse(BaseModel):
    """Response schema returned only at link invite creation (contains plaintext token path)."""

    invite_url: str
    expires_at: datetime


class AuditLogResponse(BaseModel):
    """Response schema for an audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str | None = None
    actor_id: str
    actor_name: str
    action: str
    target_type: str | None = None
    target_id: str | None = None
    target_name: str | None = None
    before_state: dict[str, Any] | None = None
    after_state: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    created_at: datetime

    @classmethod
    def from_orm_log(cls, log: Any) -> "AuditLogResponse":
        """Build response from AuditLog ORM object (handles log_metadata → metadata rename)."""
        return cls(
            id=log.id,
            workspace_id=log.workspace_id,
            actor_id=log.actor_id,
            actor_name=log.actor_name,
            action=log.action,
            target_type=log.target_type,
            target_id=log.target_id,
            target_name=log.target_name,
            before_state=log.before_state,
            after_state=log.after_state,
            metadata=log.log_metadata,
            created_at=log.created_at,
        )


class InviteAcceptResponse(BaseModel):
    """Outcome of redeeming an invite token.

    A second redemption by an existing member is a no-op, not an error: the
    message says so and the role reported is the one they already hold.
    """

    message: str
    workspace_id: str
    role: str
    already_member: bool = False


class InvitePreviewResponse(BaseModel):
    """What an invite leads to, shown before the person joins."""

    workspace_id: str
    workspace_name: str
    organization_name: str
    #: The role the invite gives, or the one the person already holds.
    role: str
    already_member: bool
