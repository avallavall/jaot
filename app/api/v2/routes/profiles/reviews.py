"""Model review endpoints.

P1.5 fusion: reviews are keyed on the unified Model (``model_project_id`` — the
marketplace identity a ``ModelProjectListing`` is published under). The public route
path keeps ``/models/catalog/{catalog_id}`` for URL stability, but the id it carries is
the model-project id. A user may review a model only after their org has *used* it —
seeded a fork ModelProject from the listing (``source_ref``) and completed an execution.
"""

import logging
import uuid
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.api.deps import DBSession
from app.api.v2.auth import get_current_user
from app.models import (
    ModelExecution,
    ModelProject,
    ModelProjectListing,
    ModelReview,
    ModelReviewReport,
    Organization,
    User,
)
from app.schemas.common import StatusResponse
from app.schemas.profile import (
    CreateReviewRequest,
    ReportRequest,
    ReviewEligibilityResponse,
    ReviewListResponse,
    ReviewResponse,
)
from app.services.marketplace_fusion import MARKETPLACE_VISIBLE
from app.services.review_rating import recompute_avg_rating
from app.shared.core.http_errors import CodedHTTPException
from app.shared.utils.pagination import paginate_query

logger = logging.getLogger(__name__)

router = APIRouter(tags=["reviews"])


def _listing_or_404(db: Session, model_id: str) -> ModelProjectListing:
    """A listing that is on the marketplace, or 404.

    The same filter every other catalogue surface uses. Without it a withdrawn
    or private listing still served its reviews to anonymous callers (while its
    own page answered 404, which the review route contradicted) and still
    accepted new reviews that notified the author.
    """
    listing = (
        db.query(ModelProjectListing)
        .filter(ModelProjectListing.model_project_id == model_id, *MARKETPLACE_VISIBLE)
        .first()
    )
    if not listing:
        raise HTTPException(status_code=404, detail="Model not found")
    return listing


@router.get("/models/catalog/{catalog_id}/reviews", response_model=ReviewListResponse)
def get_model_reviews(
    catalog_id: str,
    db: DBSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ReviewListResponse:
    """Get reviews for a model (``catalog_id`` is the model-project id)."""
    listing = _listing_or_404(db, catalog_id)

    query = (
        db.query(ModelReview)
        .filter(
            ModelReview.model_project_id == catalog_id,
            ModelReview.is_visible == True,  # noqa: E712
        )
        .order_by(ModelReview.created_at.desc())
    )

    reviews, total = paginate_query(query, page, page_size)

    # Batch pre-fetch users and organizations to avoid N+1 queries
    user_ids = list({r.user_id for r in reviews if r.user_id})
    org_ids = list({r.organization_id for r in reviews if r.organization_id})
    users = (
        {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    )
    orgs = (
        {o.id: o for o in db.query(Organization).filter(Organization.id.in_(org_ids)).all()}
        if org_ids
        else {}
    )

    items = []
    for r in reviews:
        user = users.get(r.user_id)
        org = orgs.get(r.organization_id)

        items.append(
            ReviewResponse(
                id=r.id,
                catalog_id=r.model_project_id,
                user_id=r.user_id,
                user_name=user.name if user else "Anonymous",
                user_avatar_url=user.avatar_url if user else None,
                organization_name=org.name if org else None,
                rating=r.rating,
                title=r.title,
                comment=r.comment,
                created_at=r.created_at,
            )
        )

    # Calculate rating distribution with a single GROUP BY query (avoids full table scan)
    distribution = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    rating_counts = (
        db.query(ModelReview.rating, func.count(ModelReview.rating))
        .filter(
            ModelReview.model_project_id == catalog_id,
            ModelReview.is_visible == True,  # noqa: E712
        )
        .group_by(ModelReview.rating)
        .all()
    )
    for rating, count in rating_counts:
        distribution[rating] = count

    return ReviewListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        avg_rating=listing.avg_rating,
        rating_distribution=distribution,
    )


@dataclass(frozen=True)
class _ReviewBlocker:
    """Why a user may not review a listing, in the shape the create route raises."""

    status_code: int
    detail: str
    code: str


def _review_blocker(db: Session, listing: ModelProjectListing, user: User) -> _ReviewBlocker | None:
    """The first rule that stops ``user`` from reviewing ``listing``, or None.

    One place for the rules, so the create route and the eligibility read can
    never disagree. The order is the order the create route has always checked.
    """
    if listing.author_organization_id == user.organization_id:
        return _ReviewBlocker(
            status.HTTP_403_FORBIDDEN,
            "You cannot review a model your own organization published.",
            "review.own_model",
        )

    existing = (
        db.query(ModelReview.id)
        .filter(
            ModelReview.model_project_id == listing.model_project_id,
            ModelReview.user_id == user.id,
        )
        .first()
    )
    if existing:
        return _ReviewBlocker(
            status.HTTP_400_BAD_REQUEST,
            "You have already reviewed this model",
            "review.already_reviewed",
        )

    # "Used it" = the org seeded a fork ModelProject from this listing and ran it.
    fork_ids = [
        pid
        for (pid,) in db.query(ModelProject.id)
        .filter(
            ModelProject.organization_id == user.organization_id,
            ModelProject.source_ref == listing.model_project_id,
        )
        .all()
    ]
    if not fork_ids:
        # Coded, so the page can say it in the reader's language; the detail is
        # English by contract and reached every locale as it was.
        return _ReviewBlocker(
            status.HTTP_403_FORBIDDEN,
            "You must use this model in the studio before reviewing",
            "review.requires_use",
        )

    executed = (
        db.query(ModelExecution.id)
        .filter(
            ModelExecution.organization_id == user.organization_id,
            ModelExecution.status == "completed",
            or_(
                ModelExecution.model_project_id.in_(fork_ids),
                and_(
                    ModelExecution.source_kind == "model_project",
                    ModelExecution.source_id.in_(fork_ids),
                ),
            ),
        )
        .first()
    )
    if not executed:
        return _ReviewBlocker(
            status.HTTP_403_FORBIDDEN,
            "You must successfully run this model before reviewing",
            "review.requires_run",
        )
    return None


@router.get(
    "/models/catalog/{catalog_id}/reviews/eligibility",
    response_model=ReviewEligibilityResponse,
)
def review_eligibility(
    catalog_id: str,
    db: DBSession,
    current_user: User = Depends(get_current_user),
) -> ReviewEligibilityResponse:
    """Whether the signed-in user may review this model, and if not, why.

    The model page asks this before it offers the review form. People filled
    in the whole form and only learned on submit that they had to use the
    model first (full-site browser test, 2026-09-25). ``code`` is the same code
    the create route would answer with.
    """
    listing = _listing_or_404(db, catalog_id)
    blocker = _review_blocker(db, listing, current_user)
    if blocker is None:
        return ReviewEligibilityResponse(can_review=True, code=None)
    return ReviewEligibilityResponse(can_review=False, code=blocker.code)


@router.post("/models/catalog/{catalog_id}/reviews", response_model=ReviewResponse)
def create_review(
    catalog_id: str,
    body: CreateReviewRequest,
    db: DBSession,
    current_user: User = Depends(get_current_user),
) -> ReviewResponse:
    """Create a review for a model. The org must have used it (seeded fork + solved).

    The author's own organization may not review it. The two gates below — a
    fork of the listing, and a completed run of that fork — are both things an
    author can do to their own model in a minute, so without this an author put
    five stars on their own listing and the marketplace showed it as the
    average.
    """
    listing = _listing_or_404(db, catalog_id)

    blocker = _review_blocker(db, listing, current_user)
    if blocker is not None:
        raise CodedHTTPException(
            status_code=blocker.status_code, detail=blocker.detail, code=blocker.code
        )

    review = ModelReview(
        id=str(uuid.uuid4()),
        model_project_id=catalog_id,
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        rating=body.rating,
        title=body.title,
        comment=body.comment,
    )

    db.add(review)
    recompute_avg_rating(db, catalog_id)

    db.commit()
    db.refresh(review)

    _notify_author_of_review(db, listing, review, reviewer=current_user)

    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()

    return ReviewResponse(
        id=review.id,
        catalog_id=review.model_project_id,
        user_id=review.user_id,
        user_name=current_user.name,
        user_avatar_url=current_user.avatar_url,
        organization_name=org.name if org else None,
        rating=review.rating,
        title=review.title,
        comment=review.comment,
        created_at=review.created_at,
    )


def _notify_author_of_review(db: Session, listing, review, *, reviewer: User) -> None:
    """Tell the author somebody reviewed their model.

    The notification type and the preference plumbing already existed
    (``NEW_REVIEW``, ``_AUTHOR_EVENT_MAP["review"]``) and nothing ever raised the
    event: adopting a model rang the author's bell, reviewing it did not.
    Mirrors the adoption notification in ``projects.py`` — every active member of
    the author org, never the author reviewing their own model, and never at the
    cost of the review that was just committed.
    """
    author_org_id = getattr(listing, "author_organization_id", None)
    if not author_org_id or author_org_id == reviewer.organization_id:
        return
    try:
        from app.services.notification_service import NotificationService  # noqa: PLC0415

        author_users = (
            db.query(User)
            .filter(
                User.organization_id == author_org_id,
                User.is_active == True,  # noqa: E712
            )
            .all()
        )
        notification_svc = NotificationService(db)
        stars = "★" * review.rating
        for author_user in author_users:
            notification_svc.send_author_notification(
                user_id=author_user.id,
                organization_id=author_org_id,
                event_type="review",
                title="New review",
                message=f"Your model '{listing.display_name}' got a review: {stars}",
                # model_name travels in the payload so the interface can write
                # this sentence in the reader's language; `message` above stays
                # as the English fallback and the API value.
                data={
                    "model_id": listing.model_project_id,
                    "model_name": listing.display_name,
                    "rating": review.rating,
                },
                link="/workspace/models",
            )
        db.commit()
    except Exception:
        # The rollback is the whole point of catching here. Without it the session
        # stays in a failed transaction and the *next* statement — the caller's
        # response serialization — raises PendingRollbackError: a 500 for a review
        # that was already committed, and a retry that now collides with the
        # unique index. Its sibling `execution_writer._notify_completed` does the
        # same, for the same reason.
        db.rollback()
        logger.warning("Failed to send review notification", exc_info=True)


@router.delete("/models/reviews/{review_id}", response_model=StatusResponse)
def delete_review(
    review_id: str,
    db: DBSession,
    current_user: User = Depends(get_current_user),
) -> StatusResponse:
    """Delete own review."""
    review = (
        db.query(ModelReview)
        .filter(
            ModelReview.id == review_id,
            ModelReview.user_id == current_user.id,
        )
        .first()
    )

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    model_id = review.model_project_id
    db.delete(review)
    recompute_avg_rating(db, model_id)

    db.commit()

    return StatusResponse(status="deleted")


@router.post("/models/reviews/{review_id}/report", response_model=StatusResponse)
def report_review(
    review_id: str,
    body: ReportRequest,
    db: DBSession,
    current_user: User = Depends(get_current_user),
) -> StatusResponse:
    """Report a review as inappropriate. One voice per person.

    This used to write straight onto the review: it set the flag and replaced
    ``report_reason`` with whatever arrived. So a reviewer could report their
    own review, one person could report the same one any number of times, and
    when two people reported it the second reason replaced the first — the
    moderator read one sentence with no way to tell whose it was, nor how many
    people had complained.

    Reporting again updates that person's reason instead of adding a voice: a
    reporter who changes their mind still counts once.
    """
    review = (
        db.query(ModelReview)
        .filter(
            ModelReview.id == review_id,
        )
        .first()
    )

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if review.user_id == current_user.id:
        raise CodedHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot report your own review. Delete it instead.",
            code="review.report_own",
        )

    existing = (
        db.query(ModelReviewReport)
        .filter(
            ModelReviewReport.review_id == review_id,
            ModelReviewReport.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        existing.reason = body.reason
    else:
        db.add(
            ModelReviewReport(
                review_id=review_id,
                user_id=current_user.id,
                organization_id=current_user.organization_id,
                reason=body.reason,
            )
        )

    review.is_reported = True
    # Kept in step with the rows so the moderation list, which reads this column,
    # shows the newest complaint rather than a stale one.
    review.report_reason = body.reason
    db.commit()

    return StatusResponse(status="reported")
