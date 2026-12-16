"""Handing an organization over to another member.

Both routes are for the organization owner. The list exists because a member
appears in no other place the owner can read unless they share a workspace.
"""

import logging

from fastapi import APIRouter, status

from app.api.deps import CurrentOrg, DBSession, OrgOwnerUser
from app.schemas.organization_ownership import (
    OrganizationMemberResponse,
    OwnershipTransferRequest,
    OwnershipTransferResponse,
)
from app.services.auth import PasswordService
from app.services.ownership_service import possible_owners, transfer_ownership
from app.shared.core.http_errors import CodedHTTPException

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organization", tags=["organization"])


@router.get("/possible-owners", response_model=list[OrganizationMemberResponse])
def list_possible_owners(
    db: DBSession,
    org: CurrentOrg,
    _owner: OrgOwnerUser,
) -> list[OrganizationMemberResponse]:
    """The active members the organization can be transferred to. Owner only."""
    return [OrganizationMemberResponse.model_validate(u) for u in possible_owners(db, org)]


@router.post("/transfer-ownership", response_model=OwnershipTransferResponse)
def transfer_organization_ownership(
    body: OwnershipTransferRequest,
    db: DBSession,
    org: CurrentOrg,
    owner: OrgOwnerUser,
) -> OwnershipTransferResponse:
    """Make another active member the owner of the organization. Owner only.

    Needs the owner's password: only the new owner can undo this. The old owner
    keeps their account and their workspace roles.
    """
    if not owner.password_hash or not PasswordService.verify_password(
        body.password, owner.password_hash
    ):
        # 403, not 401: the web client reads a 401 as an expired session.
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid password",
            code="organization.wrong_password",
        )

    _, new_owner = transfer_ownership(db, org.id, owner, body.new_owner_id)
    db.commit()
    logger.info("Organization %s transferred: %s -> %s", org.id, owner.id, new_owner.id)
    return OwnershipTransferResponse(new_owner_id=new_owner.id, new_owner_name=new_owner.name)
