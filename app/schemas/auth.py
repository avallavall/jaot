"""Authentication schemas.

Contains both API-key-based and email/password-based auth schemas.
"""

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import NormalizedEmail


#: The signup form scores a password as it is typed and shows the verdict under
#: the field. Twelve identical letters scored "weak" and the account was created
#: anyway — a meter that stops nothing. This is the same rule, on the server,
#: where it is the one that counts: length is not variety, so a password needs
#: something beyond one repeated character class.
def _password_is_too_simple(password: str) -> bool:
    classes = (
        any(c.islower() for c in password) and any(c.isupper() for c in password),
        any(c.isdigit() for c in password),
        any(not c.isalnum() for c in password),
    )
    return not any(classes)


_TOO_SIMPLE_MESSAGE = (
    "This password is only lower-case letters. Add a capital, a digit or a symbol."
)


class LoginRequest(BaseModel):
    """Login request schema (API key based)."""

    api_key: str


class LoginResponse(BaseModel):
    """Login response with user and org info."""

    success: bool
    user: dict[str, Any]
    organization: dict[str, Any]
    permissions: dict[str, Any]


class SignupRequest(BaseModel):
    """User signup request (API key flow)."""

    email: NormalizedEmail
    name: str = Field(..., min_length=2)
    organization_name: str = Field(..., min_length=2)


class SignupResponse(BaseModel):
    """Signup response."""

    user_id: str
    organization_id: str
    api_key: str
    message: str


class SignupInviteRequest(BaseModel):
    """The token of the workspace invite the person followed."""

    invite_token: str = Field(..., min_length=1, max_length=256)


class SignupInviteResponse(BaseModel):
    """What the invite leads to: shown above the signup form."""

    workspace_name: str
    organization_name: str
    role: str


class SignupStatusResponse(BaseModel):
    """Whether this instance is taking new accounts.

    Public: the signup page asks before drawing the form. It used to find out by
    submitting — the POST answered 503 and everything typed was replaced by
    "Registration is currently closed".
    """

    enabled: bool


class PlanLimitsResponse(BaseModel):
    """Plan tier limits exposed to the frontend."""

    max_variables: int
    max_solve_time_seconds: int
    max_daily_solves: int
    allowed_features: list[str]


class MeResponse(BaseModel):
    """Current user info response."""

    user_id: str
    user_name: str
    user_email: str | None
    organization_id: str
    organization_name: str
    is_admin: bool
    # READ-ONLY signal derived server-side from Organization.owner_user_id == user.id.
    # FE uses this for UI gating (mutating controls); actual authorization checks
    # remain server-side on OrgOwnerUser dep (app/api/deps.py). Default False is
    # the safe choice so callers that receive a response without this field
    # (e.g. old cached responses) never silently gain owner privileges. (D-7.1-06)
    is_org_owner: bool = False
    skill_level: str = "beginner"
    guidance_state: dict[str, Any] | None = None
    email_verified: bool = False
    plan_limits: PlanLimitsResponse | None = None


class TokenPayload(BaseModel):
    """JWT token payload (for future use)."""

    sub: str  # user_id
    org: str  # organization_id
    admin: bool = False
    exp: int | None = None


class EmailLoginRequest(BaseModel):
    """Email login request."""

    email: NormalizedEmail
    password: str
    remember_me: bool = False


class EmailSignupRequest(BaseModel):
    """Email signup with password."""

    email: NormalizedEmail
    name: str = Field(..., min_length=2)
    #: Required without an invite. With one, the account joins the organization
    #: that sent it and no organization is created, so no name is asked for.
    organization_name: str | None = Field(default=None, min_length=2)
    password: str = Field(..., min_length=12)
    confirm_password: str = Field(..., min_length=12)

    @field_validator("password")
    @classmethod
    def _reject_a_password_of_one_kind(cls, value: str) -> str:
        if _password_is_too_simple(value):
            raise ValueError(_TOO_SIMPLE_MESSAGE)
        return value

    tos_accepted: bool = Field(default=False)
    #: The language the person signed up in. Every email JAOT sends afterwards is
    #: keyed off User.locale, and nothing else writes it at account creation —
    #: without this the whole translated email programme went out in English.
    locale: str | None = Field(default=None, max_length=10)
    #: The token of the workspace invite the person followed to sign up. Signup
    #: used to open a new organization every time, and accepting an invite
    #: refuses an account of another organization, so an invited person with no
    #: account could never join the team.
    invite_token: str | None = Field(default=None, min_length=1, max_length=256)

    @model_validator(mode="after")
    def passwords_match(self) -> "EmailSignupRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self

    @model_validator(mode="after")
    def organization_or_invite(self) -> "EmailSignupRequest":
        if self.invite_token is None and not self.organization_name:
            raise ValueError("organization_name is required when signing up without an invite")
        return self


class EmailSignupResponse(BaseModel):
    """Email signup response."""

    user_id: str
    organization_id: str
    api_key: str
    message: str
    email_verified: bool
    #: Set when the signup redeemed an invite: the workspace the account joined.
    joined_workspace_id: str | None = None


class ForgotPasswordRequest(BaseModel):
    """Forgot password request."""

    email: NormalizedEmail


class ResetPasswordRequest(BaseModel):
    """Reset password request."""

    token: str
    password: str = Field(..., min_length=12)

    @field_validator("password")
    @classmethod
    def _reject_a_password_of_one_kind(cls, value: str) -> str:
        if _password_is_too_simple(value):
            raise ValueError(_TOO_SIMPLE_MESSAGE)
        return value


class VerifyEmailRequest(BaseModel):
    """Email verification request."""

    token: str


class VerifyEmailResponse(BaseModel):
    """What opening a verification link did.

    The same page opens two kinds of link: the one that verifies the address an
    account signed up with, and the one that confirms a new address. The page
    says which happened.
    """

    success: bool = True
    message: str
    #: True when the link switched the account to a new address.
    email_changed: bool = False
    #: The account's address after this link, when it changed.
    email: str | None = None


class ChangePasswordRequest(BaseModel):
    """Change the password of the signed-in account."""

    current_password: str = Field(..., min_length=1, max_length=1024)
    new_password: str = Field(..., min_length=12, max_length=1024)

    @field_validator("new_password")
    @classmethod
    def _reject_a_password_of_one_kind(cls, value: str) -> str:
        if _password_is_too_simple(value):
            raise ValueError(_TOO_SIMPLE_MESSAGE)
        return value


class EmailChangeRequest(BaseModel):
    """Ask to move the signed-in account to another email address."""

    new_email: NormalizedEmail
    current_password: str = Field(..., min_length=1, max_length=1024)


class EmailSentResponse(BaseModel):
    """The answer of an endpoint that sends an email with a link in it."""

    success: bool = True
    message: str
    #: False when the mail server refused the email. Nothing was delivered.
    sent: bool
    #: True when the address was verified already, so nothing was sent.
    already_verified: bool = False


class TokenRefreshResponse(BaseModel):
    """Token refresh response."""

    success: bool
    message: str


class AuthTokenResponse(BaseModel):
    """Auth token response (login/signup with email)."""

    success: bool
    user: dict[str, Any]
    organization: dict[str, Any]
    permissions: dict[str, Any]
    email_verified: bool
