"use client";

import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { api, ModelCatalogItem } from "@/lib/api";
import { getErrorMessage, getErrorStatus, translateApiError } from "@/lib/errors";
import { loginPathReturningTo } from "@/lib/return-path";
import { useAuth } from "@/contexts/AuthContext";
import { useTemplateTranslation } from "@/hooks/useTemplateTranslation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useDialog } from "@/components/ui/dialog-custom";
import {
  ArrowLeft,
  Heart,
  Star,
  Building2,
  ExternalLink,
  Flag,
  Package,
  Shield,
} from "lucide-react";
import type { Review } from "@/lib/types";
import { ModelTabs } from "@/components/marketplace/ModelTabs";
import { ImageGallery } from "@/components/marketplace/ImageGallery";
import { cn } from "@/lib/utils";
import { useDateFormat } from "@/hooks/useDateFormat";

interface ReviewsResponse {
  items: Review[];
  total: number;
  avg_rating?: number;
  rating_distribution?: Record<number, number>;
}

/**
 * The heading over the review list, and the one control beside it.
 *
 * A logged-out visitor used to be handed the whole form — five star controls
 * and two text fields — and it accepted everything they typed. Submit made no
 * request at all and pushed straight to /login, so the rating, the title and
 * the review were gone with nothing offering to bring them back. The main
 * action higher up the same page already says "Sign in to use this model", so
 * the page knows before the typing starts. Say it here too.
 *
 * The same goes for a signed-in reader who has not used the model yet, or has
 * reviewed it already: `blockedReason` says why, in place of the button.
 */
export function ReviewsHeader({
  total,
  isAuthenticated,
  isOwnModel,
  blockedReason = null,
  onWrite,
  onSignIn,
}: {
  /** How many reviews there are, or null while they are still loading. */
  total: number | null;
  isAuthenticated: boolean;
  /** The reader's organization published this model, so it cannot review it. */
  isOwnModel: boolean;
  /** Why a signed-in reader cannot review yet, already translated; null when they can. */
  blockedReason?: string | null;
  onWrite: () => void;
  onSignIn: () => void;
}) {
  const t = useTranslations("marketplace.detail");

  return (
    <div className="flex items-center justify-between mb-6">
      <h2 className="text-lg font-semibold">
        {t("reviews")} {total !== null && t("reviewCount", { count: total })}
      </h2>
      {isOwnModel ? (
        // Both gates on a review are things an author can do to their own model
        // in a minute, so the server refuses this one; saying so here means the
        // form is never offered for something that cannot be sent.
        <p className="text-sm text-muted-foreground">{t("cannotReviewOwnModel")}</p>
      ) : isAuthenticated && blockedReason ? (
        <p className="text-sm text-muted-foreground" data-testid="marketplace-review-blocked">
          {blockedReason}
        </p>
      ) : (
        <Button
          variant="outline"
          size="sm"
          onClick={isAuthenticated ? onWrite : onSignIn}
          data-testid="marketplace-write-review"
        >
          {isAuthenticated ? t("writeReview") : t("signInToReview")}
        </Button>
      )}
    </div>
  );
}

export function ModelDetailClient({ modelId }: { modelId: string }) {
  const t = useTranslations("marketplace.detail");
  const tError = useTranslations("errors.codes");
  const { day } = useDateFormat();
  const router = useRouter();
  const dialog = useDialog();
  const { isAuthenticated, organization } = useAuth();
  const tmpl = useTemplateTranslation(modelId);

  const [model, setModel] = useState<ModelCatalogItem | null>(null);
  const [reviews, setReviews] = useState<ReviewsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openingStudio, setOpeningStudio] = useState(false);
  // Favourites were only reachable from the lists, so marking one from the model
  // you were reading meant navigating away and finding it again.
  const [isFavorite, setIsFavorite] = useState(false);
  const [togglingFavorite, setTogglingFavorite] = useState(false);

  // Review form
  const [showReviewForm, setShowReviewForm] = useState(false);
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewTitle, setReviewTitle] = useState("");
  const [reviewComment, setReviewComment] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  // Why the reader cannot review yet, as the code a submit would be refused
  // with. People filled in the whole form and only then learned they had to
  // use the model first (full-site browser test, 2026-09-25).
  const [reviewBlockCode, setReviewBlockCode] = useState<string | null>(null);

  // Report
  const [reportingReviewId, setReportingReviewId] = useState<string | null>(null);
  const [reportReason, setReportReason] = useState("");

  useEffect(() => {
    loadModel();
    loadReviews();
  }, [modelId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!isAuthenticated) {
      setIsFavorite(false);
      return;
    }
    let cancelled = false;
    api
      .getFavorites()
      .then((favs) => {
        if (!cancelled) setIsFavorite(favs.some((f) => f.id === modelId));
      })
      .catch(() => {
        // The heart is an extra, not the page: an unreadable list leaves it unset.
      });
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated, modelId]);

  const loadReviewEligibility = useCallback(async () => {
    try {
      const status = await api.getReviewEligibility(modelId);
      setReviewBlockCode(status.can_review ? null : status.code);
    } catch {
      // Unknown: offer the form, and the submit says why if it is refused.
      setReviewBlockCode(null);
    }
  }, [modelId]);

  useEffect(() => {
    if (!isAuthenticated) {
      setReviewBlockCode(null);
      return;
    }
    void loadReviewEligibility();
  }, [isAuthenticated, loadReviewEligibility]);

  const toggleFavorite = async () => {
    const next = !isFavorite;
    setTogglingFavorite(true);
    // Optimistic: the heart answers the click, and reverts if the server refuses.
    setIsFavorite(next);
    try {
      if (next) {
        await api.addFavorite(modelId);
      } else {
        await api.removeFavorite(modelId);
      }
    } catch {
      setIsFavorite(!next);
      dialog.showError(t("failedToUpdateFavorite"));
    } finally {
      setTogglingFavorite(false);
    }
  };

  const loadModel = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getCatalogModel(modelId);
      setModel(data);
    } catch (err) {
      setError(getErrorMessage(err, t("failedToLoad")));
    } finally {
      setLoading(false);
    }
  };

  const loadReviews = async () => {
    try {
      const data = await api.getCatalogReviews(modelId);
      setReviews(data as unknown as ReviewsResponse);
    } catch (err) {
      console.warn('Failed to load reviews:', err);
    }
  };

  // P1.5 fusion: "Use in studio" is THE way to use a marketplace model — it SEEDS
  // a fork ModelProject and opens the workspace (the legacy activate flow is gone).
  // A model whose generator can't materialize from its example input yields a
  // 422 → an honest message rather than a broken redirect.
  const handleUseInStudio = async () => {
    if (!model) return;
    if (!isAuthenticated) {
      router.push(loginPathReturningTo(`/marketplace/${modelId}`));
      return;
    }
    setOpeningStudio(true);
    try {
      const project = await api.createProjectFromMarketplace(model.id);
      router.push(`/studio/${project.id}/build`);
    } catch (err) {
      setOpeningStudio(false);
      const status = getErrorStatus(err);
      dialog.showError(
        status === 422
          ? t("useInStudioUnavailable")
          : getErrorMessage(err, t("useInStudioFailed")),
      );
    }
  };

  const handleSubmitReview = async () => {
    if (!reviewRating) {
      return;
    }

    if (!isAuthenticated) {
      router.push(loginPathReturningTo(`/marketplace/${modelId}`));
      return;
    }

    setSubmittingReview(true);
    try {
      await api.createReview(modelId, {
        rating: reviewRating,
        title: reviewTitle || undefined,
        comment: reviewComment || undefined,
      });
      dialog.showSuccess(t("reviewSubmitted"), t("thankYou"));
      setShowReviewForm(false);
      setReviewRating(5);
      setReviewTitle("");
      setReviewComment("");
      loadReviews();
      void loadReviewEligibility();
    } catch (err) {
      // The API's `detail` is English by contract; a refusal that names itself
      // is rendered from its code instead.
      dialog.showError(
        translateApiError(err, tError, getErrorMessage(err, t("failedToSubmitReview"))),
      );
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleReportReview = async (reviewId: string) => {
    if (!reportReason.trim()) {
      dialog.showError(t("provideReportReason"));
      return;
    }

    try {
      await api.reportReview(reviewId, { reason: reportReason });
      dialog.showSuccess(t("reportSubmitted"), t("reportThankYou"));
      setReportingReviewId(null);
      setReportReason("");
    } catch (err) {
      dialog.showError(getErrorMessage(err, t("failedToReport")));
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-12" aria-busy="true">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        <span className="sr-only">{t("loadingDetails")}</span>
      </div>
    );
  }

  if (error || !model) {
    return (
      <div className="container mx-auto px-4 py-8">
        <div className="p-4 bg-destructive/10 text-destructive rounded-lg mb-4">
          {error || t("modelNotFound")}
        </div>
        <Button onClick={() => router.push("/marketplace")}>
          {t("backToCatalog")}
        </Button>
      </div>
    );
  }

  // The reader's organization published this model, so it cannot review it.
  const isOwnModel =
    reviewBlockCode === "review.own_model" ||
    Boolean(organization?.id && model.author_organization_id === organization.id);
  const reviewBlockedReason =
    reviewBlockCode && reviewBlockCode !== "review.own_model" ? tError(reviewBlockCode) : null;

  const hasSectionContent = Boolean(
    model.section_overview ||
      model.section_features ||
      model.section_how_it_works ||
      model.section_example_io ||
      model.section_changelog,
  );

  return (
    <div className="container mx-auto px-4 py-8 max-w-4xl">
      <Link
        href="/marketplace"
        className="flex items-center gap-2 text-muted-foreground hover:text-foreground mb-6"
      >
        <ArrowLeft className="w-4 h-4" />
        {t("backToCatalog")}
      </Link>

      <div className="bg-card border rounded-lg p-4 sm:p-8 mb-8">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4 mb-6">
          <div className="flex items-start gap-4">
            {model.logo_url ? (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img src={model.logo_url} alt="" className="w-12 h-12 sm:w-16 sm:h-16 rounded-xl object-cover flex-shrink-0" />
            ) : (
              <div className="w-12 h-12 sm:w-16 sm:h-16 rounded-xl bg-muted flex items-center justify-center flex-shrink-0">
                <Package className="w-6 h-6 sm:w-8 sm:h-8 text-muted-foreground" />
              </div>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2 sm:gap-3 mb-2">
                <h1 className="text-xl sm:text-2xl font-bold">{tmpl.displayName(model.display_name)}</h1>
                {model.is_official && (
                  <span className="px-2 py-1 bg-blue-100 text-blue-800 rounded text-xs font-medium">
                    OFFICIAL
                  </span>
                )}
              </div>

              {model.author_name && (
                <div className="flex items-center gap-2 mb-4">
                  <Link
                    href={`/marketplace/authors/${model.author_organization_id}`}
                    className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
                  >
                    <Building2 className="w-4 h-4" />
                    {t("by", { author: model.author_name })}
                    <ExternalLink className="w-3 h-3" />
                  </Link>
                  {model.author_verified && (
                    <Badge variant="default" className="gap-1 text-xs">
                      <Shield className="w-3 h-3" />
                      {t("verified")}
                    </Badge>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="text-left sm:text-right">
            <div className="text-sm text-muted-foreground mb-4">
            </div>
            <div className="flex flex-col sm:flex-row gap-2 sm:justify-end">
              {isAuthenticated ? (
                <div className="flex flex-col items-stretch sm:items-end gap-1.5">
                  <div className="flex gap-2 sm:justify-end">
                    <Button
                      variant="outline"
                      size="lg"
                      onClick={toggleFavorite}
                      disabled={togglingFavorite}
                      data-testid="marketplace-detail-favorite"
                      aria-pressed={isFavorite}
                      title={isFavorite ? t("removeFromFavorites") : t("addToFavorites")}
                      aria-label={isFavorite ? t("removeFromFavorites") : t("addToFavorites")}
                    >
                      <Heart
                        className={cn("w-4 h-4", isFavorite && "fill-current text-red-500")}
                      />
                    </Button>
                    <Button
                      onClick={handleUseInStudio}
                      disabled={openingStudio || model.can_open_in_studio === false}
                      size="lg"
                      className="flex-1 sm:flex-none"
                      data-testid="marketplace-use-in-studio"
                    >
                      <Package className="w-4 h-4 mr-2" />
                      {openingStudio ? t("openingStudio") : t("useInStudio")}
                    </Button>
                  </div>
                  {/* Disabled up front instead of failing the click with a 422 —
                      legacy demo listings carry no materializable content. */}
                  {model.can_open_in_studio === false && (
                    <p className="text-xs text-muted-foreground max-w-[16rem] sm:text-right">
                      {t("useInStudioUnavailable")}
                    </p>
                  )}
                </div>
              ) : (
                <Button
                  onClick={() => router.push(loginPathReturningTo(`/marketplace/${modelId}`))}
                  size="lg"
                  className="w-full sm:w-auto"
                >
                  {t("signInToUse")}
                </Button>
              )}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6 border-t">
          <div className="text-center">
            <div className="flex items-center justify-center gap-1 text-xl font-bold text-primary">
              <Star className="w-5 h-5 fill-current" />
              {model.avg_rating?.toFixed(1) || "\u2014"}
            </div>
            <div className="text-xs text-muted-foreground">{t("rating")}</div>
          </div>
          <div className="text-center">
            <div className="text-xl font-bold text-primary">
              {model.total_activations}
            </div>
            <div className="text-xs text-muted-foreground">{t("activations")}</div>
          </div>
          <div className="text-center">
            <div className="text-xl font-bold text-primary">
              {model.total_executions}
            </div>
            <div className="text-xs text-muted-foreground">{t("executions")}</div>
          </div>
          <div className="text-center">
            <div className="text-xl font-bold text-primary">
              {model.success_rate ? `${(model.success_rate * 100).toFixed(0)}%` : "\u2014"}
            </div>
            <div className="text-xs text-muted-foreground">{t("successRate")}</div>
          </div>
        </div>
      </div>

      {model.screenshot_urls && model.screenshot_urls.length > 0 && (
        <div className="bg-card border rounded-lg p-6 mb-8">
          <h2 className="text-lg font-semibold mb-4">{t("screenshots")}</h2>
          <ImageGallery screenshots={model.screenshot_urls} modelName={model.display_name} />
        </div>
      )}

      {hasSectionContent && (
        <div className="bg-card border rounded-lg p-6 mb-8">
          <ModelTabs model={model} />
        </div>
      )}

      {/* Fallback description for models without section content */}
      {model.description && !hasSectionContent && (
        <div className="bg-card border rounded-lg p-6 mb-8">
          <h2 className="text-lg font-semibold mb-4">{t("description")}</h2>
          <p className="text-muted-foreground whitespace-pre-wrap">
            {tmpl.description(model.description)}
          </p>
        </div>
      )}

      {model.tags && model.tags.length > 0 && (
        <div className="bg-card border rounded-lg p-6 mb-8">
          <div className="flex flex-wrap gap-2">
            {[...new Set(model.tags)].map((tag) => (
              <span
                key={tag}
                className="px-3 py-1 bg-muted rounded-full text-sm text-muted-foreground"
              >
                {tag}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="bg-card border rounded-lg p-6">
        <ReviewsHeader
          total={reviews?.total ?? null}
          isAuthenticated={isAuthenticated}
          isOwnModel={isOwnModel}
          blockedReason={reviewBlockedReason}
          onWrite={() => setShowReviewForm(!showReviewForm)}
          onSignIn={() => router.push(loginPathReturningTo(`/marketplace/${modelId}`))}
        />

        {reviews && reviews.total > 0 && (
          <div className="mb-6 p-4 bg-muted/50 rounded-lg">
            <div className="flex items-center gap-4">
              <div className="text-center">
                <div className="text-3xl font-bold text-primary">
                  {reviews.avg_rating?.toFixed(1)}
                </div>
                <div className="flex items-center justify-center gap-0.5">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <Star
                      key={star}
                      className={`w-4 h-4 ${
                        star <= (reviews.avg_rating || 0)
                          ? "fill-current text-primary"
                          : "text-muted-foreground"
                      }`}
                    />
                  ))}
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  {t("totalReviews", { count: reviews.total })}
                </div>
              </div>
              <div className="flex-1 space-y-1">
                {[5, 4, 3, 2, 1].map((rating) => (
                  <div key={rating} className="flex items-center gap-2 text-sm">
                    <span className="w-3">{rating}</span>
                    <Star className="w-3 h-3 text-muted-foreground" />
                    <div className="flex-1 h-2 bg-muted rounded-full overflow-hidden">
                      <div
                        className="h-full bg-primary"
                        style={{
                          width: `${
                            reviews.total > 0
                              ? (((reviews.rating_distribution?.[rating] ?? 0) / reviews.total) * 100)
                              : 0
                          }%`,
                        }}
                      />
                    </div>
                    <span className="w-8 text-muted-foreground">
                      {reviews.rating_distribution?.[rating] ?? 0}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {showReviewForm && (
          <div className="mb-6 p-4 border rounded-lg">
            <h3 className="font-medium mb-4">{t("writeYourReview")}</h3>

            <div className="mb-4">
              <label className="block text-sm font-medium mb-2" id="review-rating-label">{t("reviewRating")}</label>
              <div className="flex gap-1" role="group" aria-labelledby="review-rating-label">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    onClick={() => setReviewRating(star)}
                    className="p-1 hover:scale-110 transition-transform"
                    aria-label={`Rate ${star} star${star !== 1 ? "s" : ""}`}
                  >
                    <Star
                      className={`w-6 h-6 ${
                        star <= reviewRating
                          ? "fill-current text-primary"
                          : "text-muted-foreground"
                      }`}
                    />
                  </button>
                ))}
              </div>
            </div>

            <div className="mb-4">
              <label htmlFor="review-title" className="block text-sm font-medium mb-2">{t("reviewTitleLabel")}</label>
              <input
                id="review-title"
                type="text"
                value={reviewTitle}
                onChange={(e) => setReviewTitle(e.target.value)}
                placeholder={t("reviewTitlePlaceholder")}
                className="w-full px-3 py-2 border rounded-md bg-background"
                maxLength={200}
              />
            </div>

            <div className="mb-4">
              <label htmlFor="review-comment" className="block text-sm font-medium mb-2">{t("reviewCommentLabel")}</label>
              <Textarea
                id="review-comment"
                value={reviewComment}
                onChange={(e) => setReviewComment(e.target.value)}
                placeholder={t("reviewCommentPlaceholder")}
                className="min-h-[100px]"
                maxLength={2000}
              />
            </div>

            <div className="flex gap-2">
              <Button
                variant="outline"
                onClick={() => setShowReviewForm(false)}
              >
                {t("cancel")}
              </Button>
              <Button
                onClick={handleSubmitReview}
                disabled={submittingReview}
              >
                {submittingReview ? t("submitting") : t("submitReview")}
              </Button>
            </div>
          </div>
        )}

        {reviews && reviews.items.length > 0 ? (
          <div className="space-y-4">
            {reviews.items.map((review) => (
              <div key={review.id} className="border-b pb-4 last:border-0">
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/user/${review.user_id}`}
                        className="font-medium hover:text-primary hover:underline"
                      >
                        {review.user_name}
                      </Link>
                      {review.organization_name && (
                        <span className="text-xs text-muted-foreground">
                          {t("from", { organization: review.organization_name })}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1 mt-1">
                      {[1, 2, 3, 4, 5].map((star) => (
                        <Star
                          key={star}
                          className={`w-4 h-4 ${
                            star <= review.rating
                              ? "fill-current text-primary"
                              : "text-muted-foreground"
                          }`}
                        />
                      ))}
                    </div>
                  </div>
                  <span className="text-xs text-muted-foreground">
                    {day(review.created_at)}
                  </span>
                </div>

                {review.title && (
                  <h4 className="font-medium mb-1">{review.title}</h4>
                )}

                {review.comment && (
                  <p className="text-sm text-muted-foreground">{review.comment}</p>
                )}

                <div className="mt-2 flex justify-end">
                  {reportingReviewId === review.id ? (
                    <div className="flex items-center gap-2 w-full">
                      <input
                        type="text"
                        value={reportReason}
                        onChange={(e) => setReportReason(e.target.value)}
                        placeholder={t("reportPlaceholder")}
                        aria-label={t("reportReview")}
                        className="flex-1 px-2 py-1 text-sm border rounded bg-background"
                        maxLength={500}
                      />
                      {/* This sends a report. It was labelled "Submit Review". */}
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() => handleReportReview(review.id)}
                        data-testid="marketplace-report-submit"
                      >
                        {t("report")}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setReportingReviewId(null);
                          setReportReason("");
                        }}
                      >
                        {t("cancel")}
                      </Button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setReportingReviewId(review.id)}
                      className="text-xs text-muted-foreground hover:text-destructive flex items-center gap-1"
                      title={t("reportReview")}
                    >
                      <Flag className="w-3 h-3" />
                      {t("report")}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-center py-8 text-muted-foreground">
            {/* The author sees "you cannot review it" just above, so the usual
                "Be the first to review this model!" would invite them to do
                what the page has just refused. */}
            {isOwnModel ? t("noReviewsOwnModel") : t("noReviews")}
          </div>
        )}
      </div>

      <dialog.DialogComponent />
    </div>
  );
}
