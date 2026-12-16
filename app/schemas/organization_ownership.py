"""Schemas for transferring the ownership of an organization."""

from pydantic import BaseModel, ConfigDict


class OrganizationMemberResponse(BaseModel):
    """A member the organization can be transferred to."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    #: False while an invited account has not chosen a password yet.
    has_password: bool


class OwnershipTransferRequest(BaseModel):
    """Who the organization goes to, confirmed with the owner's password."""

    new_owner_id: str
    password: str


class OwnershipTransferResponse(BaseModel):
    """The member who owns the organization now."""

    new_owner_id: str
    new_owner_name: str
