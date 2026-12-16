"use client";

import { useEffect, useState, use } from "react";
import { useTranslations } from "next-intl";
import { api, ApiError } from "@/lib/api";
import { translateApiError } from "@/lib/errors";
import { loginPathReturningTo, signupPathForInvite } from "@/lib/return-path";
import type { InvitePreview } from "@/lib/types";
import { useAuth } from "@/contexts/AuthContext";
import { useRoleLabel } from "@/components/workspaces/PermissionTooltip";
import { Button } from "@/components/ui/button";
import { CheckCircle, XCircle, Loader2, UserPlus } from "lucide-react";
import Link from "next/link";

interface JoinPageProps {
  params: Promise<{ token: string }>;
}

type JoinState = "loading" | "asking" | "joining" | "joined" | "member" | "error";

export default function JoinPage({ params }: JoinPageProps) {
  const { token } = use(params);
  const { isAuthenticated, isLoading, logout } = useAuth();
  const t = useTranslations("auth");
  const tError = useTranslations("errors.codes");
  const roleLabel = useRoleLabel();
  const [joinState, setJoinState] = useState<JoinState>("loading");
  const [invite, setInvite] = useState<InvitePreview | null>(null);
  const [failure, setFailure] = useState<unknown>(null);

  const refuse = (err: unknown) => {
    setFailure(err);
    setJoinState("error");
  };

  // Ask what the invite leads to. Opening the link used to join at once: a
  // person who only wanted to look was a member already, and the page never said
  // of what. An anonymous visitor is not moved: the page below offers both ways
  // in. It used to send everybody to /login, and an invited person with no
  // account had no account to log in with.
  useEffect(() => {
    if (isLoading || !isAuthenticated) return;
    let cancelled = false;
    api
      .previewInvite(token)
      .then((preview) => {
        if (cancelled) return;
        setInvite(preview);
        setJoinState(preview.already_member ? "member" : "asking");
      })
      .catch((err) => {
        if (cancelled) return;
        setFailure(err);
        setJoinState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated, isLoading, token]);

  const join = async () => {
    setJoinState("joining");
    try {
      const accepted = await api.acceptInvite(token);
      setInvite((prev) => (prev ? { ...prev, role: accepted.role } : prev));
      setJoinState(accepted.already_member ? "member" : "joined");
    } catch (err) {
      refuse(err);
    }
  };

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-8 h-8 animate-spin mx-auto mb-3 text-primary" />
          <p className="text-muted-foreground">{t("join.processing")}</p>
        </div>
      </div>
    );
  }

  // Not signed in. Creating an account from here carries the invite through
  // signup, and the new account is made inside the inviting organization.
  // Signing in comes back here to accept.
  if (!isAuthenticated) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center max-w-md mx-4">
          <UserPlus className="w-16 h-16 mx-auto mb-4 text-primary" />
          <h1 className="text-2xl font-bold mb-2">{t("join.invitedTitle")}</h1>
          <p className="text-muted-foreground mb-6">{t("join.invitedMessage")}</p>
          <div className="flex gap-3 justify-center">
            <Button asChild>
              <Link href={signupPathForInvite(token)}>{t("join.createAccount")}</Link>
            </Button>
            <Button variant="outline" asChild>
              <Link href={loginPathReturningTo(`/join/${token}`)}>{t("join.signIn")}</Link>
            </Button>
          </div>
        </div>
      </div>
    );
  }

  if (joinState === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-8 h-8 animate-spin mx-auto mb-3 text-primary" />
          <p className="text-muted-foreground">{t("join.processing")}</p>
        </div>
      </div>
    );
  }

  if (invite && joinState !== "error") {
    const values = {
      workspace: invite.workspace_name,
      organization: invite.organization_name,
      role: roleLabel(invite.role),
    };
    if (joinState === "asking" || joinState === "joining") {
      return (
        <div className="min-h-screen flex items-center justify-center">
          <div className="text-center max-w-md mx-4">
            <UserPlus className="w-16 h-16 mx-auto mb-4 text-primary" />
            <h1 className="text-2xl font-bold mb-2 break-words">
              {t("join.confirmTitle", values)}
            </h1>
            <p className="text-muted-foreground mb-6">{t("join.confirmMessage", values)}</p>
            <div className="flex gap-3 justify-center">
              <Button onClick={join} disabled={joinState === "joining"}>
                {joinState === "joining" ? t("join.accepting") : t("join.joinButton")}
              </Button>
              <Button variant="outline" asChild>
                <Link href="/workspace/workspaces">{t("join.notNow")}</Link>
              </Button>
            </div>
          </div>
        </div>
      );
    }
    const already = joinState === "member";
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center max-w-md mx-4">
          <CheckCircle className="w-16 h-16 mx-auto mb-4 text-green-500" />
          <h1 className="text-2xl font-bold mb-2">
            {already ? t("join.alreadyTitle") : t("join.successTitle")}
          </h1>
          <p className="text-muted-foreground mb-6">
            {already ? t("join.alreadyMessage", values) : t("join.successMessage", values)}
          </p>
          <Button asChild>
            <Link href={`/workspace/workspaces/${invite.workspace_id}`}>
              {t("join.openWorkspace")}
            </Link>
          </Button>
        </div>
      </div>
    );
  }

  // Signed in with an account of another organization. An account belongs to
  // one organization, so this one cannot join. The way that works is a new
  // account made from this link, which needs signing out first.
  const otherOrganization =
    failure instanceof ApiError && failure.code === "invite.other_organization";

  return (
    <div className="min-h-screen flex items-center justify-center">
      <div className="text-center max-w-md mx-4">
        <XCircle className="w-16 h-16 mx-auto mb-4 text-destructive" />
        <h1 className="text-2xl font-bold mb-2">{t("join.errorTitle")}</h1>
        {/* One sentence. The generic "may have expired, been revoked, or
            already been used" was printed above the server's own reason, so
            the page said the same thing twice in both languages. The generic
            one is the fallback for a refusal that named nothing. */}
        <p className="text-muted-foreground mb-4" data-testid="join-error-message">
          {/* The API's `detail` is English by contract: render the code. */}
          {translateApiError(failure, tError, t("join.acceptFailed"))}
        </p>
        <div className="flex gap-3 justify-center">
          {otherOrganization ? (
            <Button onClick={() => logout(signupPathForInvite(token))}>
              {t("join.signOutAndCreate")}
            </Button>
          ) : (
            <Button asChild>
              <Link href="/workspace">{t("join.goToDashboard")}</Link>
            </Button>
          )}
          {otherOrganization ? (
            <Button variant="outline" asChild>
              <Link href="/workspace">{t("join.goToDashboard")}</Link>
            </Button>
          ) : (
            <Button variant="outline" asChild>
              <Link href="/login">{t("join.signIn")}</Link>
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
