"""Profile schemas for organizations, users, and reviews."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrganizationPublicProfile(BaseModel):
    """Public profile of an organization."""

    id: str
    name: str
    slug: str | None = None
    bio: str | None = None
    logo_url: str | None = None
    website_url: str | None = None
    linkedin_url: str | None = None
    twitter_url: str | None = None
    is_verified: bool = False
    # Listed in the public directory. The profile page reads it back into its
    # checkbox; without it the box always loaded unchecked and every save of
    # the page switched the listing off.
    is_public_profile: bool = False
    created_at: datetime
    # Stats
    total_models_published: int = 0
    total_activations: int = 0
    total_executions: int = 0
    total_reviews: int = 0
    avg_rating: float | None = None

    model_config = ConfigDict(from_attributes=True)


class UserPublicProfile(BaseModel):
    """Public profile of a user."""

    id: str
    name: str
    #: Same value as ``name``. Kept so the clients that read it do not break.
    display_name: str | None = None
    slug: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    linkedin_url: str | None = None
    twitter_url: str | None = None
    organization_id: str
    organization_name: str | None = None
    organization_verified: bool = False
    created_at: datetime
    # Stats
    total_reviews: int = 0
    avg_rating_given: float | None = None

    model_config = ConfigDict(from_attributes=True)


class ReviewResponse(BaseModel):
    """Response for a model review."""

    id: str
    catalog_id: str
    user_id: str
    user_name: str
    user_avatar_url: str | None = None
    organization_name: str | None = None
    rating: int
    title: str | None = None
    comment: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewListResponse(BaseModel):
    """Paginated list of reviews."""

    items: list[ReviewResponse]
    total: int
    page: int
    page_size: int
    avg_rating: float | None = None
    rating_distribution: dict[int, int]  # {1: count, 2: count, ...}


class ReviewEligibilityResponse(BaseModel):
    """Whether the current user may review a model, and the reason when not."""

    can_review: bool
    # One of the codes the create route refuses with: review.own_model,
    # review.already_reviewed, review.requires_use, review.requires_run.
    code: str | None = None


class CreateReviewRequest(BaseModel):
    """Request to create a review."""

    rating: int = Field(..., ge=1, le=5)
    title: str | None = Field(None, max_length=200)
    comment: str | None = Field(None, max_length=2000)


class UpdateOrgProfileRequest(BaseModel):
    """Request to update organization profile."""

    slug: str | None = Field(None, max_length=100)
    bio: str | None = Field(None, max_length=1000)
    logo_url: str | None = Field(None, max_length=500)
    website_url: str | None = Field(None, max_length=500)
    linkedin_url: str | None = Field(None, max_length=500)
    twitter_url: str | None = Field(None, max_length=500)
    is_public_profile: bool | None = None


class UpdateUserProfileRequest(BaseModel):
    """Request to update user profile."""

    slug: str | None = Field(None, max_length=100)
    #: Sets the user's name (``users.name``), the one shown everywhere.
    display_name: str | None = Field(None, max_length=100)
    bio: str | None = Field(None, max_length=500)
    avatar_url: str | None = Field(None, max_length=500)
    linkedin_url: str | None = Field(None, max_length=500)
    twitter_url: str | None = Field(None, max_length=500)
    is_public_profile: bool | None = None
    locale: str | None = Field(None, max_length=10)


class ReportRequest(BaseModel):
    """Request to report a review."""

    reason: str = Field(..., max_length=500)


class UserReviewResponse(BaseModel):
    """Review written by a user."""

    id: str
    catalog_id: str
    model_name: str
    rating: int
    title: str | None = None
    comment: str | None = None
    created_at: datetime


class ReviewReportResponse(BaseModel):
    """One person's report of one review."""

    user_id: str
    user_name: str | None = None
    reason: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReportedReviewResponse(BaseModel):
    """A review flagged for moderation, and who flagged it.

    The review row carries one flag and one reason, and the endpoint used to
    overwrite that reason on every call: one person could report the same review
    any number of times, two people's reasons collapsed into the last one
    written, and a moderator could not tell whose it was. ``reports`` is the
    real record now; ``report_reason`` stays as the newest of them so the
    existing list keeps reading.
    """

    id: str
    catalog_id: str
    model_name: str | None = None
    user_id: str
    user_name: str | None = None
    rating: int
    title: str | None = None
    comment: str | None = None
    report_reason: str | None = None
    #: How many separate people reported it. One person counts once, however
    #: many times they pressed the button.
    report_count: int = 0
    reports: list[ReviewReportResponse] = Field(default_factory=list)
    is_visible: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReportedReviewListResponse(BaseModel):
    """Paginated list of reviews awaiting moderation."""

    items: list[ReportedReviewResponse]
    total: int
    page: int
    page_size: int


class OrganizationVerificationResponse(BaseModel):
    """Outcome of flipping an organization's verified badge."""

    status: str
    organization_id: str


class ReviewVisibilityResponse(BaseModel):
    """Outcome of flipping a review's visibility."""

    status: str
    is_visible: bool
