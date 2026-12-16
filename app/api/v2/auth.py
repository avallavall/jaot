"""Auth endpoints for API v2.

Supports both API key auth (existing) and email/password auth (new).
"""

import hashlib
import logging
import math
import secrets
from datetime import timedelta
from typing import Any, cast

import jwt as pyjwt
from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Organization, RefreshToken, User, Workspace
from app.schemas.auth import (
    ChangePasswordRequest,
    EmailChangeRequest,
    EmailLoginRequest,
    EmailSentResponse,
    EmailSignupRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MeResponse,
    PlanLimitsResponse,
    ResetPasswordRequest,
    SignupInviteRequest,
    SignupInviteResponse,
    SignupRequest,
    SignupResponse,
    SignupStatusResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.schemas.common import SuccessResponse
from app.services.auth import APIKeyService, JWTService, PasswordService
from app.services.auth.password_service import DUMMY_HASH
from app.services.email_service import EmailService, send_link_email
from app.services.platform_settings_service import PlatformSettingsService as PSS
from app.services.workspace_invite_service import (
    add_member_from_invite,
    find_redeemable_invite,
    refuse_other_email,
)
from app.shared.core.http_errors import CodedHTTPException
from app.shared.core.rate_limiter import check_rate_limit, check_rate_limit_hourly

# From the leaf rather than app.api.deps: deps builds CurrentUser on top of this
# module, so importing it back from there is a cycle.
from app.shared.db.dependencies import DBSession
from app.shared.utils.datetime_helpers import utcnow
from app.shared.utils.request_helpers import get_client_ip

logger = logging.getLogger(__name__)


def _token_bucket(token: str) -> str:
    """A rate-limit key that belongs to one token.

    It was ``token[:16]``. Every token this service signs starts with the same
    base64 header (``eyJhbGciOiJIUzI1``), so all users shared one bucket, and
    a hundred junk requests blocked every password reset and every email
    verification on the instance until midnight.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]


def _rate_limit_or_raise(key: str, limit_per_minute: int, limit_per_day: int) -> None:
    """Check rate limit and raise 429 if exceeded."""
    allowed, rate_info = check_rate_limit(key, limit_per_minute, limit_per_day)
    if not allowed:
        raise HTTPException(status_code=429, detail=rate_info)


def _sign_in_rate_limit_or_raise(key: str, limit_per_minute: int, limit_per_day: int) -> None:
    """The same guard, refused in the words of what it actually counts.

    The limiter writes its refusal for a caller who has spent their own quota:
    "You have exceeded your daily rate limit of 300 requests." Signing in is
    neither. The key is the client's IP, so the budget is shared by everyone
    behind one office address, and the 300 is a number no page shows — the
    organization row says 100,000 a day and the instance setting says 5,000, so
    a reader who goes looking finds two figures and neither is this one.

    ``detail`` is the limiter's object, unchanged, because clients read
    ``retry_after`` off it. The code and params beside it are what the login
    page renders in the reader's language (see 04-patterns.md §6).
    """
    allowed, rate_info = check_rate_limit(key, limit_per_minute, limit_per_day)
    if allowed:
        return

    info: dict[str, Any] = dict(rate_info or {})
    retry_after = int(info.get("retry_after") or 0)
    if retry_after > 60:
        # The daily window; it reopens at midnight UTC, so this is hours away.
        hours = max(1, math.ceil(retry_after / 3600))
        raise CodedHTTPException(
            status_code=429,
            detail=info,
            code="auth.sign_in_rate_day",
            params={"hours": hours},
        )
    raise CodedHTTPException(
        status_code=429,
        detail=info,
        code="auth.sign_in_rate_minute",
    )


# Cookie security: derive from DEBUG setting (secure=True in production)
_cookie_secure = not settings.DEBUG

#: A cookie the browser's scripts can read. It says "this browser has a session"
#: and nothing else: its value is always "1". The real session cookies are
#: httpOnly, so the page could not tell whether to ask /auth/me, and every
#: anonymous page view made three failing calls (/auth/me, /auth/refresh,
#: /auth/me). The page asks only when this cookie is there. It is set and
#: cleared with the session cookies.
SESSION_HINT_COOKIE = "jaot_session"


def _set_session_hint(response: Response, max_age: int) -> None:
    response.set_cookie(
        key=SESSION_HINT_COOKIE,
        value="1",
        httponly=False,
        secure=_cookie_secure,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def clear_session_cookies(response: Response) -> None:
    """Remove both session cookies and the session hint from the browser."""
    response.delete_cookie("jaot_access_token", path="/", secure=_cookie_secure, samesite="lax")
    response.delete_cookie(
        "jaot_refresh_token", path="/api/v2/auth", secure=_cookie_secure, samesite="lax"
    )
    response.delete_cookie(SESSION_HINT_COOKIE, path="/", secure=_cookie_secure, samesite="lax")


def _session_hint_clear_header() -> str:
    """The Set-Cookie value that removes the session hint."""
    carrier = Response()
    carrier.delete_cookie(SESSION_HINT_COOKIE, path="/", secure=_cookie_secure, samesite="lax")
    return carrier.headers["set-cookie"]


def _refresh_refused(detail: str) -> HTTPException:
    """A 401 from /auth/refresh. It also removes the session hint.

    The session is over, so the next page view should not ask for it again.
    """
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"set-cookie": _session_hint_clear_header()},
    )


def _refresh_payload(request: Request, db: Session) -> dict[str, Any] | None:
    """The decoded refresh cookie of this request, or None."""
    cookie = request.cookies.get("jaot_refresh_token")
    if not cookie:
        return None
    try:
        payload = JWTService.decode_token(cookie, db=db)
    except pyjwt.InvalidTokenError:
        return None
    if payload.get("type") != "refresh":
        return None
    return payload


def _session_hint_max_age(request: Request, db: Session) -> int:
    """Seconds the hint should live: as long as the refresh cookie does.

    Without a readable refresh cookie, the default session length. If the hint
    outlives the session, the next page view asks once, is refused, and the
    hint is removed.
    """
    payload = _refresh_payload(request, db)
    exp = payload.get("exp") if payload else None
    if isinstance(exp, (int, float)):
        return max(0, int(exp - utcnow().timestamp()))
    return PSS.get_int(db, "JWT_REFRESH_TOKEN_EXPIRE_DAYS") * 86400


# Account lockout constants
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15

router = APIRouter()


def get_current_user(request: Request) -> User:
    """Get the current authenticated user from request state.

    The AuthMiddleware validates the API key or JWT cookie and attaches
    the user to request.state.

    Raises:
        HTTPException 401 if user not authenticated
    """
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Provide a valid API key in Authorization header.",
        )
    return cast(User, user)


def get_current_organization(request: Request) -> Organization:
    """Get the current organization from request state."""
    org = getattr(request.state, "organization", None)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Provide a valid API key in Authorization header.",
        )
    return cast(Organization, org)


def _set_auth_cookies(
    response: JSONResponse,
    access_token: str,
    refresh_token: str,
    remember_me: bool = False,
    db: Session | None = None,
) -> None:
    """Set httpOnly JWT cookies on the response."""
    # Access token: 30 minutes
    if db is not None:
        access_expire = PSS.get_int(db, "JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    else:
        access_expire = 30  # safe default when no db
    response.set_cookie(
        key="jaot_access_token",
        value=access_token,
        httponly=True,
        secure=_cookie_secure,
        samesite="lax",
        path="/",
        max_age=access_expire * 60,
    )
    # Refresh token: scoped to refresh endpoint
    if db is not None:
        remember_days = PSS.get_int(db, "JWT_REFRESH_TOKEN_REMEMBER_DAYS")
        expire_days = PSS.get_int(db, "JWT_REFRESH_TOKEN_EXPIRE_DAYS")
    else:
        remember_days = 30  # safe default when no db
        expire_days = 7
    max_age = remember_days * 86400 if remember_me else expire_days * 86400
    response.set_cookie(
        key="jaot_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=_cookie_secure,
        samesite="lax",
        path="/api/v2/auth",
        max_age=max_age,
    )
    # Lives exactly as long as the refresh cookie, so both end together.
    _set_session_hint(response, max_age)


def _build_auth_response_data(user: User, org: Organization) -> dict[str, Any]:
    """Build the common auth response body."""
    return {
        "success": True,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "is_admin": user.is_admin,
        },
        "organization": {
            "id": org.id,
            "name": org.name,
        },
        "permissions": {
            "ai_builder_enabled": getattr(org, "ai_builder_enabled", False),
        },
        "email_verified": getattr(user, "email_verified", False),
    }


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, db: DBSession) -> LoginResponse:
    """Validate API key and return user/org info.

    Used by frontend to validate credentials and get initial state.
    """
    # Rate limit login by API key prefix to prevent brute force (limits configurable in admin settings)
    key_prefix = request.api_key[:12] if len(request.api_key) >= 12 else request.api_key
    _rate_limit_or_raise(
        f"login:{key_prefix}",
        PSS.get_int(db, "AUTH_LOGIN_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_LOGIN_RATE_LIMIT_PER_DAY"),
    )

    # Verify API key using the service
    result = APIKeyService.verify_key(db, request.api_key)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    api_key_record, user, org = result

    return LoginResponse(
        success=True,
        user={
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "is_admin": user.is_admin,
        },
        organization={
            "id": org.id,
            "name": org.name,
        },
        permissions={
            "ai_builder_enabled": org.ai_builder_enabled,
        },
    )


@router.post("/login/email")
def login_email(
    body: EmailLoginRequest,
    request: Request,
    db: DBSession,
) -> Response:
    """Authenticate with email and password.

    Returns JWT access/refresh cookies and user info.
    """
    # Rate limit login by IP to prevent brute force (limits configurable in admin settings)
    client_ip = get_client_ip(request)
    _sign_in_rate_limit_or_raise(
        f"login_ip:{client_ip}",
        PSS.get_int(db, "AUTH_LOGIN_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_LOGIN_RATE_LIMIT_PER_DAY"),
    )

    user = db.query(User).filter(User.email == body.email).first()

    # Check account lockout (before password verification)
    if user and user.locked_until and user.locked_until > utcnow():
        minutes_left = int((user.locked_until - utcnow()).total_seconds() / 60) + 1
        raise CodedHTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Account temporarily locked. Try again in {minutes_left} minutes.",
            code="auth.account_locked",
            params={"minutes": minutes_left},
        )

    # Timing-safe: always verify password even if user not found
    if not user or not user.password_hash:
        PasswordService.verify_password("dummy", DUMMY_HASH)
        raise CodedHTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            code="auth.invalid_credentials",
        )

    # Verify password
    if not PasswordService.verify_password(body.password, user.password_hash):
        # Increment in SQL. A read-add-write in Python let K guesses sent at once
        # (each spending ~20 ms in argon2 on the same stale count) raise the
        # counter by one, so a burst got about five guesses per failure the
        # lockout counts instead of five in total.
        attempts = db.execute(
            update(User)
            .where(User.id == user.id)
            .values(failed_login_attempts=func.coalesce(User.failed_login_attempts, 0) + 1)
            .returning(User.failed_login_attempts)
        ).scalar_one()
        if attempts >= MAX_FAILED_ATTEMPTS:
            db.execute(
                update(User)
                .where(User.id == user.id)
                .values(locked_until=utcnow() + timedelta(minutes=LOCKOUT_DURATION_MINUTES))
            )
        db.commit()
        raise CodedHTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            code="auth.invalid_credentials",
        )

    # Reset lockout on successful login
    if user.failed_login_attempts > 0:
        user.failed_login_attempts = 0
        user.locked_until = None

    # Rehash if needed (parameter upgrade)
    if PasswordService.needs_rehash(user.password_hash):
        user.password_hash = PasswordService.hash_password(body.password)
        db.commit()

    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Organization not found",
        )

    # A deactivated account (an admin's "Delete" deactivates too) was handed a
    # session and a refresh token here. Every later request refused it, so the
    # person saw a successful sign-in and then the login page, with no reason.
    # Checked after the password, so the answer tells nothing to a guesser.
    if not user.is_active or not org.is_active:
        db.commit()  # keep the reset of failed attempts above
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is disabled. Contact the administrator of this site.",
            code="auth.account_disabled",
        )

    access_token = JWTService.create_access_token(
        user_id=user.id,
        org_id=org.id,
        is_admin=user.is_admin,
        db=db,
    )
    refresh_token_str, jti = JWTService.create_refresh_token(
        user_id=user.id,
        remember_me=body.remember_me,
        db=db,
    )

    days = (
        PSS.get_int(db, "JWT_REFRESH_TOKEN_REMEMBER_DAYS")
        if body.remember_me
        else PSS.get_int(db, "JWT_REFRESH_TOKEN_EXPIRE_DAYS")
    )
    rt_record = RefreshToken(
        user_id=user.id,
        jti=jti,
        expires_at=utcnow() + timedelta(days=days),
    )
    db.add(rt_record)
    db.commit()

    # Fire-and-forget: log login analytics event
    try:
        from app.services.analytics_service import AnalyticsService
        from app.shared.constants import event_types as evt

        analytics = AnalyticsService(db)
        analytics.log_event(
            user_id=user.id,
            org_id=user.organization_id,
            event_type=evt.USER_LOGIN,
            ip_address=client_ip,
            metadata={"method": "email"},
        )
    except Exception:
        logger.debug("Failed to log analytics event", exc_info=True)

    response_data = _build_auth_response_data(user, org)
    response = JSONResponse(content=response_data)
    _set_auth_cookies(response, access_token, refresh_token_str, body.remember_me, db=db)

    return response


@router.get("/signup/status", response_model=SignupStatusResponse)
def signup_status(db: DBSession) -> SignupStatusResponse:
    """Whether this instance is taking new accounts.

    Public — the prefix ``/api/v2/auth/signup`` already is. The signup page asks
    this before drawing the form: it used to find out by submitting, so a
    visitor filled in five fields, pressed the button, and had everything they
    typed replaced by "Registration is currently closed".
    """
    return SignupStatusResponse(enabled=PSS.get_bool(db, "REGISTRATION_ENABLED"))


@router.post("/signup/invite", response_model=SignupInviteResponse)
def signup_invite(body: SignupInviteRequest, db: DBSession) -> SignupInviteResponse:
    """What an invite link leads to, for a person who has no account yet.

    Public, like the rest of ``/auth/signup``. The signup page asks before it
    draws the form, so an expired or revoked link says so at once. The answer
    names the workspace to whoever holds the token, which is what the token is
    for. It does not say which address an email invite was sent to.
    """
    invite = find_redeemable_invite(db, body.invite_token)
    workspace_name, organization_name = (
        db.query(Workspace.name, Organization.name)
        .join(Organization, Organization.id == Workspace.organization_id)
        .filter(Workspace.id == invite.workspace_id)
        .one()
    )
    return SignupInviteResponse(
        workspace_name=workspace_name, organization_name=organization_name, role=invite.role
    )


@router.post("/signup/email")
def signup_email(
    body: EmailSignupRequest,
    request: Request,
    db: DBSession,
) -> Response:
    """Create a new user with email and password.

    Returns JWT cookies and user info. While registration is closed, only a
    request with a valid ``invite_token`` creates an account.
    """
    client_ip = get_client_ip(request)
    _rate_limit_or_raise(
        f"signup_ip:{client_ip}",
        PSS.get_int(db, "AUTH_SIGNUP_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_SIGNUP_RATE_LIMIT_PER_DAY"),
    )

    # Closed registration keeps strangers out. An invite is an admin letting one
    # person in, and the account goes into that admin's organization, so it works
    # either way. The token is checked below, before anything is written.
    if body.invite_token is None and not PSS.get_bool(db, "REGISTRATION_ENABLED"):
        raise HTTPException(
            status_code=503,
            detail=("Registration is currently disabled. Contact support@jaot.io for access."),
        )

    if not body.tos_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must accept the Terms of Service to create an account.",
        )

    existing_user = db.query(User).filter(User.email == body.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Signing up from an invite link. The account is created INSIDE the
    # organization that sent the invite, and the invite is redeemed in the same
    # transaction. Signup used to open a new organization every time, and
    # accepting refuses an account of another organization, so an invited person
    # with no account could never join. The checks are the ones the accept
    # route makes; a refused invite creates no account at all.
    invite = None
    if body.invite_token is not None:
        invite = find_redeemable_invite(db, body.invite_token)
        refuse_other_email(invite, body.email)

    password_hash = PasswordService.hash_password(body.password)

    if invite is not None:
        organization = (
            db.query(Organization).filter(Organization.id == invite.organization_id).one()
        )
        org_id = organization.id
    else:
        limits = PSS.get_instance_limits(db)
        org_prefix = PSS.get_str(db, "ID_PREFIX_ORGANIZATION")
        org_id = f"{org_prefix}{secrets.token_hex(8)}"
        organization = Organization(
            id=org_id,
            name=body.organization_name,
            rate_limit_per_minute=limits["rate_limit_per_minute"],
            rate_limit_per_day=limits["rate_limit_per_day"],
        )
        db.add(organization)

    usr_prefix = PSS.get_str(db, "ID_PREFIX_USER")
    user_id = f"{usr_prefix}{secrets.token_hex(8)}"
    user = User(
        id=user_id,
        email=body.email,
        name=body.name,
        organization_id=org_id,
        # Public signups are plain members of their own org, NEVER platform
        # admins. `is_admin` (app/models/user.py) derives from role=="admin",
        # which is the gate for /api/v2/admin/* — see app/api/deps.py.
        role="member",
        password_hash=password_hash,
        email_verified=False,
        tos_accepted_at=utcnow() if body.tos_accepted else None,
        locale=body.locale,
    )
    db.add(user)
    db.flush()

    if invite is not None:
        # A plain member of the inviting organization, never its owner.
        add_member_from_invite(db, invite, user)
    else:
        # The signup creator owns the organization they just created. This is the
        # ONLY ownership signal (OrgOwnerUser dep). It does NOT grant platform-admin.
        organization.owner_user_id = user_id

    # No API key is made here. The account signs in with a session cookie, and
    # a key made at signup was never shown anywhere: a live credential nobody
    # knew they had (full-site browser test, 2026-09-25). Keys are created on
    # the API keys page, where the value is shown once.

    access_token = JWTService.create_access_token(
        user_id=user.id,
        org_id=org_id,
        is_admin=False,
        db=db,
    )
    refresh_token_str, jti = JWTService.create_refresh_token(user_id=user.id, db=db)

    rt_record = RefreshToken(
        user_id=user.id,
        jti=jti,
        expires_at=utcnow() + timedelta(days=PSS.get_int(db, "JWT_REFRESH_TOKEN_EXPIRE_DAYS")),
    )
    db.add(rt_record)

    db.commit()
    db.refresh(organization)
    db.refresh(user)

    # Send verification email (best-effort)
    _send_verification_email(db, user_id, str(body.email), body.locale)

    # Fire-and-forget: log signup and org creation analytics events
    try:
        from app.services.analytics_service import AnalyticsService
        from app.shared.constants import event_types as evt

        analytics = AnalyticsService(db)
        analytics.log_event(
            user_id=user_id,
            org_id=org_id,
            event_type=evt.USER_SIGNUP,
            metadata={"method": "email", "invited": invite is not None},
        )
        if invite is None:
            analytics.log_event(
                user_id=user_id,
                org_id=org_id,
                event_type=evt.ORG_CREATE,
                metadata={"org_name": organization.name},
            )
    except Exception:
        logger.debug("Failed to log analytics event", exc_info=True)

    response_data = {
        "user_id": user_id,
        "organization_id": org_id,
        "message": (
            "Welcome to JAOT! Your account has been created. "
            "Please check your email to verify your address."
        ),
        "email_verified": False,
        "joined_workspace_id": invite.workspace_id if invite is not None else None,
    }
    response = JSONResponse(content=response_data, status_code=201)
    _set_auth_cookies(response, access_token, refresh_token_str, db=db)

    return response


def _send_verification_email(db: Session, user_id: str, email: str, locale: str | None) -> bool:
    """Email the "verify your address" link. Returns True when it was sent."""
    from app.services import email_layout

    token = JWTService.create_verification_token(user_id, db=db, email=email)
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    try:
        subject, html = email_layout.verify_email(verify_url, locale)
    except Exception:
        logger.warning("The verification email could not be built", exc_info=True)
        return False
    return send_link_email(
        to=email, subject=subject, html=html, link=verify_url, purpose="verify email", db=db
    )


def _invalid_verification_link() -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid verification token",
        code="auth.verification_link_invalid",
    )


def _email_taken(email: str) -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Another account already uses that email address.",
        code="auth.email_taken",
        params={"email": email},
    )


def _apply_email_change(db: Session, user: User, payload: dict[str, Any]) -> VerifyEmailResponse:
    """Switch the account to the address the link was sent to.

    The link names the address it was sent to. It is good only while the account
    still has the address and the password it had when the change was asked for:
    once the switch happens, the same link no longer matches, and a password
    change in between ends it.

    It must also be the latest link the account asked for. Someone who mistypes
    the new address and asks again must not leave the first link working in a
    stranger's inbox, and a change made and then undone must not bring an old
    link back to life.
    """
    new_email = payload.get("email")
    if not isinstance(new_email, str) or not new_email:
        raise _invalid_verification_link()
    same_email = payload.get("ef") == JWTService.email_fingerprint(user.email)
    same_password = payload.get("pwf") == JWTService.password_fingerprint(user.password_hash)
    latest = bool(user.email_change_nonce) and payload.get("n") == user.email_change_nonce
    if not (same_email and same_password and latest):
        raise _invalid_verification_link()

    taken = db.query(User.id).filter(User.email == new_email, User.id != user.id).first()
    if taken:
        raise _email_taken(new_email)

    user.email = new_email
    user.email_verified = True
    user.email_verified_at = utcnow()
    user.email_change_nonce = None
    try:
        db.commit()
    except IntegrityError:
        # Another account took the address between the check and the commit.
        db.rollback()
        raise _email_taken(new_email) from None

    return VerifyEmailResponse(
        success=True,
        message="Your email address has been changed",
        email_changed=True,
        email=new_email,
    )


@router.post("/verify-email", response_model=VerifyEmailResponse)
def verify_email(body: VerifyEmailRequest, db: DBSession) -> VerifyEmailResponse:
    """Verify user email with a token.

    The same endpoint confirms a new address asked for on My Profile. That link
    carries a token of type ``email_change``, and opening it switches the
    account to the new address.
    """
    _rate_limit_or_raise(
        f"verify_email:{_token_bucket(body.token)}",
        PSS.get_int(db, "AUTH_VERIFY_EMAIL_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_VERIFY_EMAIL_RATE_LIMIT_PER_DAY"),
    )

    try:
        payload = JWTService.decode_token(body.token, db=db)
    except pyjwt.ExpiredSignatureError:
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link has expired",
            code="auth.verification_link_expired",
        ) from None
    except pyjwt.InvalidTokenError:
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification token",
            code="auth.verification_link_invalid",
        ) from None

    token_type = payload.get("type")
    if token_type not in ("verify", "email_change") or not payload.get("sub"):
        raise _invalid_verification_link()

    user = db.query(User).filter(User.id == payload["sub"]).first()
    if not user:
        # Deliberately the same code the client shows for a malformed token: a
        # verification form must not become a way to test whether an id exists.
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User not found",
            code="auth.verification_link_invalid",
        )

    if token_type == "email_change":
        return _apply_email_change(db, user, payload)

    # A link sent to an address the account no longer has verifies nothing.
    # Links issued before the fingerprint existed carry no "ef" and still work.
    if "ef" in payload and payload["ef"] != JWTService.email_fingerprint(user.email):
        raise _invalid_verification_link()

    user.email_verified = True
    user.email_verified_at = utcnow()
    db.commit()

    return VerifyEmailResponse(success=True, message="Email verified successfully")


@router.post("/forgot-password", response_model=SuccessResponse)
def forgot_password(body: ForgotPasswordRequest, db: DBSession) -> SuccessResponse:
    """Send a password reset email.

    Always returns 200 to prevent email enumeration.
    """
    # Rate limit by email: 3 per hour
    allowed, rate_info = check_rate_limit_hourly(
        f"reset:{body.email}",
        limit_per_hour=PSS.get_int(db, "AUTH_PASSWORD_RESET_RATE_LIMIT_PER_HOUR"),
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=rate_info)

    # Find user (only send if found and has password)
    user = db.query(User).filter(User.email == body.email).first()
    if user and user.password_hash:
        try:
            from app.services import email_layout

            reset_token = JWTService.create_reset_token(user.id, user.password_hash, db=db)
            reset_url = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
            subject, html = email_layout.reset_password(reset_url, user.locale)
            send_link_email(
                to=str(body.email),
                subject=subject,
                html=html,
                link=reset_url,
                purpose="password reset",
                db=db,
            )
        except Exception as e:
            logger.warning(f"Failed to send reset email: {e}")

    # Always return success (anti-enumeration)
    return SuccessResponse(
        success=True,
        message="If this email is registered, you will receive a password reset link",
    )


@router.post("/reset-password", response_model=SuccessResponse)
def reset_password(body: ResetPasswordRequest, db: DBSession) -> SuccessResponse:
    """Reset password using a token.

    Also takes the token of an invitation an administrator sent (type
    ``invite``). The new account's owner chooses a first password here.
    """
    _rate_limit_or_raise(
        f"reset_password:{_token_bucket(body.token)}",
        PSS.get_int(db, "AUTH_RESET_TOKEN_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_RESET_TOKEN_RATE_LIMIT_PER_DAY"),
    )

    try:
        payload = JWTService.decode_token(body.token, db=db)
    except (pyjwt.ExpiredSignatureError, pyjwt.InvalidTokenError):
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link has expired or is invalid",
            code="auth.reset_link_invalid",
        ) from None

    token_type = payload.get("type")
    if token_type not in ("reset", "invite") or not payload.get("sub"):
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link has expired or is invalid",
            code="auth.reset_link_invalid",
        )

    # Locked like /auth/refresh locks it, so a rotation in flight cannot leave a
    # token behind that the revocation below misses.
    user = db.query(User).filter(User.id == payload["sub"]).with_for_update().first()
    if not user:
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link has expired or is invalid",
            code="auth.reset_link_invalid",
        )

    # An invitation names the address it went to. An administrator who
    # corrects a mistyped address and sends it again leaves the first link
    # behind, and that one must not let its reader in.
    if token_type == "invite" and payload.get("ef") != JWTService.email_fingerprint(user.email):
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link has expired or is invalid",
            code="auth.reset_link_invalid",
        )

    # A reset link is good once. The token carries a fingerprint of the password
    # it was issued against; the reset below changes the password, so the second
    # use of the same link no longer matches. Without this the link kept working
    # for its whole hour, and anyone who saw it later — a forwarded mail, browser
    # history, a mail gateway log — could keep changing the password.
    if payload.get("pwf") != JWTService.password_fingerprint(user.password_hash):
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link has expired or is invalid",
            code="auth.reset_link_invalid",
        )

    user.password_hash = PasswordService.hash_password(body.password)

    # Resetting the password is the way out of a lockout the app itself offers,
    # so it has to clear one. Without this the user was told the reset worked and
    # login still answered 423 until the lock aged out.
    user.locked_until = None
    user.failed_login_attempts = 0

    # The invitation went to this address and somebody opened it, so the
    # address is theirs.
    if token_type == "invite" and not user.email_verified:
        user.email_verified = True
        user.email_verified_at = utcnow()

    # Revoke all existing refresh tokens (force re-login everywhere)
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked.is_(False),
    ).update({"revoked": True})

    db.commit()

    return SuccessResponse(
        success=True,
        message="Password has been reset. Please log in with your new password.",
    )


@router.post("/refresh")
def refresh_token(request: Request, db: DBSession) -> Response:
    """Refresh access token using refresh token cookie.

    Implements token rotation: old refresh token is revoked and a new one
    is issued. A refusal also removes the session hint cookie.
    """
    refresh_cookie = request.cookies.get("jaot_refresh_token")
    if not refresh_cookie:
        raise _refresh_refused("No refresh token")

    try:
        payload = JWTService.decode_token(refresh_cookie, db=db)
    except pyjwt.ExpiredSignatureError:
        raise _refresh_refused("Refresh token expired") from None
    except pyjwt.InvalidTokenError:
        raise _refresh_refused("Invalid refresh token") from None

    if payload.get("type") != "refresh" or not payload.get("jti") or not payload.get("sub"):
        raise _refresh_refused("Invalid refresh token")

    # The user row is locked before the rotation, as a password change and a
    # reset lock it before they revoke the tokens. Without it, a change that
    # ran while a rotation was in flight revoked the old token (already
    # revoked) and missed the new one, which was not committed yet: a stolen
    # session that kept refreshing survived the change.
    user = db.query(User).filter(User.id == payload["sub"]).with_for_update().first()
    if not user or not user.is_active:
        raise _refresh_refused("User not found")

    # Rotation in one statement. It read the row and then marked it, so two
    # requests with the same token both found it unrevoked and both got a new
    # pair: a stolen token could be replayed alongside the real one.
    rotated = db.execute(
        update(RefreshToken)
        .where(RefreshToken.jti == payload["jti"], RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    if rotated.rowcount != 1:
        db.rollback()
        raise _refresh_refused("Refresh token revoked")

    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org or not org.is_active:
        raise _refresh_refused("Organization not found")

    new_access_token = JWTService.create_access_token(
        user_id=user.id,
        org_id=org.id,
        is_admin=user.is_admin,
        db=db,
    )
    # "Remember me" is carried in the token. Every rotation used to issue the
    # short lifetime, so a 30-day sign-in ended after 7 days without a visit.
    remember_me = payload.get("remember") is True
    new_refresh_str, new_jti = JWTService.create_refresh_token(
        user_id=user.id, remember_me=remember_me, db=db
    )
    days = PSS.get_int(
        db,
        "JWT_REFRESH_TOKEN_REMEMBER_DAYS" if remember_me else "JWT_REFRESH_TOKEN_EXPIRE_DAYS",
    )

    new_rt_record = RefreshToken(
        user_id=user.id,
        jti=new_jti,
        expires_at=utcnow() + timedelta(days=days),
    )
    db.add(new_rt_record)
    db.commit()

    response = JSONResponse(content={"success": True, "message": "Token refreshed"})
    _set_auth_cookies(response, new_access_token, new_refresh_str, remember_me, db=db)
    return response


@router.post("/logout")
def logout(request: Request, db: DBSession) -> Response:
    """Log out by clearing cookies and revoking refresh token."""
    # Revoke refresh token if present
    refresh_cookie = request.cookies.get("jaot_refresh_token")
    if refresh_cookie:
        try:
            payload = JWTService.decode_token(refresh_cookie, db=db)
            jti = payload.get("jti")
            if jti:
                rt_record = db.query(RefreshToken).filter(RefreshToken.jti == jti).first()
                if rt_record:
                    rt_record.revoked = True
                    db.commit()
        except (pyjwt.ExpiredSignatureError, pyjwt.InvalidTokenError):
            pass  # Token already invalid, just clear cookies

    response = JSONResponse(content={"success": True, "message": "Logged out"})
    clear_session_cookies(response)
    return response


@router.get("/me", response_model=MeResponse)
def get_me(
    request: Request,
    response: Response,
    db: DBSession,
) -> MeResponse:
    """Get current authenticated user info.

    Works with both JWT cookie and API key authentication.

    A cookie session with no session hint gets one here. A browser signed in
    before the hint existed has the session cookies and no hint. Its first
    successful call to this endpoint adds the hint.
    """
    user = get_current_user(request)
    org = get_current_organization(request)

    cookie_session = bool(request.cookies.get("jaot_access_token")) and (
        getattr(request.state, "api_key", None) is None
    )
    if cookie_session and SESSION_HINT_COOKIE not in request.cookies:
        _set_session_hint(response, _session_hint_max_age(request, db))

    limits = PSS.get_instance_limits(db)
    plan_limits = PlanLimitsResponse(
        max_variables=limits["max_variables"],
        max_solve_time_seconds=limits["max_solve_time_seconds"],
        max_daily_solves=limits["max_daily_solves"],
        allowed_features=limits["allowed_features"],
    )

    # D-7.1-06: is_org_owner is a READ-ONLY signal derived server-side.
    # org.owner_user_id may be NULL (legacy orgs created before the column
    # was added) — treat NULL as "no owner set" → False for safety.
    is_org_owner = bool(org.owner_user_id and org.owner_user_id == user.id)

    return MeResponse(
        user_id=user.id,
        user_name=user.name,
        user_email=user.email,
        organization_id=org.id,
        organization_name=org.name,
        is_admin=user.is_admin,
        is_org_owner=is_org_owner,
        skill_level=user.skill_level,
        guidance_state=user.guidance_state,
        email_verified=getattr(user, "email_verified", False),
        plan_limits=plan_limits,
    )


# -- The signed-in user's own account: password, email, verification ---------
#
# These three endpoints are NOT in PUBLIC_PATHS: the middleware answers 401
# before they run when nobody is signed in. They live under /api/v2/auth so the
# browser sends the refresh cookie (its path is /api/v2/auth), which is how a
# password change tells the current session from the others.


def _account_owner(request: Request, db: Session, *, lock: bool = False) -> User:
    """The signed-in user, loaded in this request's session so it can be changed.

    ``lock`` takes the row lock that /auth/refresh takes before it rotates a
    token. A password change needs it to see every token it must revoke.
    """
    principal = get_current_user(request)
    query = db.query(User).filter(User.id == principal.id)
    user = (query.with_for_update() if lock else query).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


def _account_change_rate_limit_or_raise(db: Session, user_id: str) -> None:
    """Per-user guard on password and email changes.

    Each attempt checks the current password, so the guard also slows down
    somebody who holds a session and guesses the password.
    """
    allowed, rate_info = check_rate_limit(
        f"account_change:{user_id}",
        PSS.get_int(db, "AUTH_ACCOUNT_CHANGE_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_ACCOUNT_CHANGE_RATE_LIMIT_PER_DAY"),
    )
    if not allowed:
        raise CodedHTTPException(
            status_code=429,
            detail=rate_info,
            code="auth.too_many_attempts",
        )


def _account_email_rate_limit_or_raise(db: Session, key: str) -> None:
    """Per-user guard on the emails a signed-in user can make JAOT send."""
    allowed, rate_info = check_rate_limit_hourly(
        key, limit_per_hour=PSS.get_int(db, "AUTH_ACCOUNT_EMAIL_RATE_LIMIT_PER_HOUR")
    )
    if not allowed:
        info: dict[str, Any] = dict(rate_info or {})
        minutes = max(1, math.ceil(int(info.get("retry_after") or 0) / 60))
        raise CodedHTTPException(
            status_code=429,
            detail=info,
            code="auth.too_many_emails",
            params={"minutes": minutes},
        )


def _require_current_password(user: User, password: str) -> None:
    """Refuse the change unless ``password`` is the account's password.

    A wrong password answers 403, not 401. The web client reads a 401 as an
    expired session: it would refresh the session and send the request again.
    """
    if not user.password_hash:
        raise CodedHTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account has no password yet.",
            code="auth.password_not_set",
        )
    if not PasswordService.verify_password(password, user.password_hash):
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The current password is not correct.",
            code="auth.wrong_current_password",
        )


@router.post("/password", response_model=SuccessResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    db: DBSession,
) -> SuccessResponse:
    """Change the password of the signed-in account.

    Needs the current password. Every other session of the account ends: its
    refresh token is revoked, so it lasts at most until its access token
    expires. The session that made the change keeps working. API keys are not
    sessions and keep working too; they are revoked on their own page.
    """
    user = _account_owner(request, db, lock=True)
    _account_change_rate_limit_or_raise(db, user.id)
    _require_current_password(user, body.current_password)

    if PasswordService.verify_password(body.new_password, user.password_hash or ""):
        raise CodedHTTPException(
            status_code=422,
            detail="The new password is the same as the current one.",
            code="auth.password_unchanged",
        )

    user.password_hash = PasswordService.hash_password(body.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None

    others = db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked.is_(False),
    )
    current = _refresh_payload(request, db)
    if current and current.get("sub") == user.id and isinstance(current.get("jti"), str):
        others = others.filter(RefreshToken.jti != current["jti"])
    others.update({"revoked": True}, synchronize_session=False)
    db.commit()

    return SuccessResponse(
        success=True,
        message="Your password has been changed. Your other sessions have been signed out.",
    )


@router.post("/email", response_model=EmailSentResponse)
def request_email_change(
    body: EmailChangeRequest,
    request: Request,
    db: DBSession,
) -> EmailSentResponse:
    """Ask to move the signed-in account to another email address.

    Needs the current password. Nothing changes yet: a link goes to the new
    address, and the account switches when someone opens it (POST
    /auth/verify-email). The current address is told that a change was asked
    for.
    """
    user = _account_owner(request, db)
    _account_change_rate_limit_or_raise(db, user.id)
    _require_current_password(user, body.current_password)

    new_email = str(body.new_email)
    if new_email == user.email:
        raise CodedHTTPException(
            status_code=422,
            detail="That is already the email address of this account.",
            code="auth.email_unchanged",
        )
    if db.query(User.id).filter(User.email == new_email, User.id != user.id).first():
        raise _email_taken(new_email)

    _account_email_rate_limit_or_raise(db, f"email_change:{user.id}")
    # Counted per new address too: each account has its own budget, so several
    # throwaway accounts could otherwise fill one stranger's inbox.
    _account_email_rate_limit_or_raise(db, f"email_change_to:{new_email}")

    from app.services import email_layout

    # Stored before the email goes out: from here on, only this link is good.
    nonce = secrets.token_urlsafe(16)
    user.email_change_nonce = nonce
    db.commit()

    token = JWTService.create_email_change_token(
        user.id, new_email, user.email, user.password_hash, nonce, db=db
    )
    confirm_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    subject, html = email_layout.email_change_confirm(confirm_url, user.locale)
    sent = send_link_email(
        to=new_email,
        subject=subject,
        html=html,
        link=confirm_url,
        purpose="email change",
        db=db,
    )

    # The current owner hears about it, whatever happened to the other email.
    try:
        subject, html = email_layout.email_change_notice(
            new_email, f"{settings.FRONTEND_URL}/forgot-password", user.locale
        )
        if not EmailService.send(to=user.email, subject=subject, html=html, db=db):
            logger.warning("The email-change notice could not be sent")
    except Exception:
        logger.warning("The email-change notice could not be sent", exc_info=True)

    return EmailSentResponse(
        success=True,
        sent=sent,
        message=(
            "We sent a confirmation link to the new address."
            if sent
            else "The confirmation email could not be sent. Try again later."
        ),
    )


@router.post("/resend-verification", response_model=EmailSentResponse)
def resend_verification(request: Request, db: DBSession) -> EmailSentResponse:
    """Send the "verify your address" email again to the signed-in user.

    Signed-in only, so it tells nobody whether an address has an account. An
    address that is verified already gets nothing, and the answer says so.
    """
    user = _account_owner(request, db)
    if user.email_verified:
        return EmailSentResponse(
            success=True,
            sent=False,
            already_verified=True,
            message="This email address is already verified.",
        )

    _account_email_rate_limit_or_raise(db, f"resend_verify:{user.id}")
    sent = _send_verification_email(db, user.id, user.email, user.locale)
    return EmailSentResponse(
        success=True,
        sent=sent,
        message=(
            "We sent a new verification link."
            if sent
            else "The verification email could not be sent. Try again later."
        ),
    )


@router.post("/signup", response_model=SignupResponse)
def signup(
    request: SignupRequest,
    raw_request: Request,
    db: DBSession,
) -> SignupResponse:
    """Create a new user and organization (API key flow).

    This is a public endpoint - no authentication required.
    """
    client_ip = get_client_ip(raw_request)
    _rate_limit_or_raise(
        f"signup_ip:{client_ip}",
        PSS.get_int(db, "AUTH_SIGNUP_RATE_LIMIT_PER_MINUTE"),
        PSS.get_int(db, "AUTH_SIGNUP_RATE_LIMIT_PER_DAY"),
    )

    if not PSS.get_bool(db, "REGISTRATION_ENABLED"):
        raise HTTPException(
            status_code=503,
            detail=("Registration is currently disabled. Contact support@jaot.io for access."),
        )

    existing_user = db.query(User).filter(User.email == request.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    limits = PSS.get_instance_limits(db)

    org_prefix = PSS.get_str(db, "ID_PREFIX_ORGANIZATION")
    org_id = f"{org_prefix}{secrets.token_hex(8)}"
    organization = Organization(
        id=org_id,
        name=request.organization_name,
        rate_limit_per_minute=limits["rate_limit_per_minute"],
        rate_limit_per_day=limits["rate_limit_per_day"],
    )
    db.add(organization)

    usr_prefix = PSS.get_str(db, "ID_PREFIX_USER")
    user_id = f"{usr_prefix}{secrets.token_hex(8)}"
    user = User(
        id=user_id,
        email=request.email,
        name=request.name,
        organization_id=org_id,
        # Public signups are plain members of their own org, NEVER platform
        # admins (see email-signup flow above and app/api/deps.py).
        role="member",
    )
    db.add(user)
    db.flush()

    # The signup creator owns the organization they just created (OrgOwnerUser).
    organization.owner_user_id = user_id

    api_key_model, plaintext_key = APIKeyService.create_api_key(
        db=db,
        user_id=user_id,
        organization_id=org_id,
        name=PSS.get_str(db, "API_KEY_DEFAULT_NAME"),
        prefix=PSS.get_str(db, "API_KEY_DEFAULT_PREFIX"),
    )

    db.commit()
    db.refresh(organization)
    db.refresh(user)

    return SignupResponse(
        user_id=user_id,
        organization_id=org_id,
        api_key=plaintext_key,
        message=(
            "Welcome to JAOT! Your organization has been created. "
            "Save your API key securely - it won't be shown again."
        ),
    )
