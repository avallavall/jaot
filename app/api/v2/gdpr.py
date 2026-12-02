"""GDPR endpoints: data export and account deletion."""

import json
import logging

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse, Response

from app.api.deps import DBSession
from app.api.v2.auth import clear_session_cookies, get_current_organization, get_current_user
from app.models import Organization, User
from app.schemas.gdpr import AccountDeleteRequest
from app.services.auth import PasswordService
from app.services.gdpr_service import delete_user_account, export_user_data
from app.shared.core.http_errors import CodedHTTPException

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/user")


@router.get("/data-export")
def data_export(
    request: Request,
    db: DBSession,
) -> Response:
    """Export all user data as a downloadable JSON file (GDPR data portability)."""
    user: User = get_current_user(request)
    org: Organization = get_current_organization(request)

    data = export_user_data(db, user, org)
    content = json.dumps(data, indent=2, default=str)

    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="jaot-data-export-{user.id}.json"',
        },
    )


@router.delete("/account")
def delete_account(
    body: AccountDeleteRequest,
    request: Request,
    db: DBSession,
) -> JSONResponse:
    """Delete user account and all associated data (GDPR right to erasure).

    Requires password confirmation and the word "DELETE" as confirmation.
    """
    user: User = get_current_user(request)

    # A wrong password is a refusal of this action, not of the session: 403.
    # It was a 401, which the web client reads as an expired session. It
    # refreshed the session, sent the DELETE a second time, and the page showed
    # nothing.
    if not user.password_hash or not PasswordService.verify_password(
        body.password, user.password_hash
    ):
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid password",
            code="account.wrong_password",
        )

    delete_user_account(db, user)
    db.commit()

    # Build response -- clear the session cookies and the session hint
    response = JSONResponse(
        content={"success": True, "message": "Account deleted successfully"},
    )
    clear_session_cookies(response)
    return response
