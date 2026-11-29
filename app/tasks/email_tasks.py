"""
Celery tasks for outgoing email.

Tasks:
    - send_notification_email: Deliver one notification off the request path

The onboarding sequence that used to live here (four emails over a new user's
first fourteen days) was removed with ADR-010.
"""

import logging
from typing import Any

from app.config import settings
from app.services.email_service import EmailService
from app.shared.core.celery_app import celery_app

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when an email send attempt fails (SMTP rejection, transport error)."""


@celery_app.task(  # type: ignore[misc]
    name="app.tasks.email_tasks.send_notification_email",
    bind=True,
    max_retries=settings.CELERY_MAX_RETRIES,
    default_retry_delay=settings.CELERY_DEFAULT_RETRY_DELAY,
)
def send_notification_email(self: Any, notification_id: str) -> dict[str, Any]:
    """Deliver one notification by email, and record only what happened.

    Off the request path on purpose. Sending inline meant a slow or unreachable
    SMTP server added up to ``SMTP_TIMEOUT`` seconds to whatever the reader had
    just done — adopting a model, leaving a review — for an email that is not
    part of that action at all. A retry here also costs the reader nothing.

    The in-app notification is written before this is queued, so a mail server
    that is down loses nothing but the copy in the inbox.
    """
    from app.models import Notification, User
    from app.services import email_layout as layout
    from app.shared.db.session import SessionLocal
    from app.shared.utils.datetime_helpers import utcnow

    db = SessionLocal()
    try:
        notification = db.query(Notification).filter(Notification.id == notification_id).first()
        if notification is None:
            # Deleted between queueing and delivery. Nothing to chase.
            logger.info("Notification %s is gone — nothing to send", notification_id)
            return {"status": "gone", "notification_id": notification_id}
        if notification.email_sent:
            return {"status": "already_sent", "notification_id": notification_id}

        user = db.query(User).filter(User.id == notification.user_id).first()
        if user is None or not user.email:
            logger.warning("No address for notification %s — not sent", notification_id)
            return {"status": "no_address", "notification_id": notification_id}

        # The title and the message carry user-supplied text: a notification
        # about an execution names the model, and a model is named by whoever
        # made it. The layout escapes what it is given.
        subject, html = layout.notification(
            notification.type,
            notification.data,
            notification.title,
            notification.message,
            notification.link,
            getattr(user, "locale", None),
        )

        sent = EmailService.send(to=user.email, subject=subject, html=html, db=db)
        if not sent:
            raise EmailDeliveryError(f"EmailService.send returned False for {notification_id}")

        notification.email_sent = True
        notification.email_sent_at = utcnow()
        db.commit()
        return {"status": "sent", "notification_id": notification_id}
    except EmailDeliveryError as exc:
        db.rollback()
        logger.error("Notification email %s failed: %s", notification_id, exc)
        raise self.retry(exc=exc) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Notification email %s failed: %s", notification_id, exc, exc_info=True)
        raise self.retry(exc=exc) from exc
    finally:
        db.close()
