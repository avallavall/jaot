"use client";

import { useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { translateApiError } from "@/lib/errors";

type ResendState = "idle" | "sending" | "sent" | "failed";

export function EmailVerificationBanner() {
  const { user, isAuthenticated, updateUser } = useAuth();
  const t = useTranslations("auth");
  const tError = useTranslations("errors.codes");
  const [state, setState] = useState<ResendState>("idle");
  const [error, setError] = useState("");

  if (!isAuthenticated || !user || user.email_verified !== false) return null;

  // A lost email left the account unverified for good: nothing sent it again.
  const resend = async () => {
    setState("sending");
    setError("");
    try {
      const result = await api.resendVerification();
      if (result.already_verified) {
        // The page's copy of the account was out of date. The banner goes.
        updateUser({ email_verified: true });
        toast.success(t("emailBanner.alreadyVerified"));
        return;
      }
      if (result.sent) {
        setState("sent");
      } else {
        setState("failed");
        setError(t("emailBanner.sendFailed"));
      }
    } catch (err) {
      setState("failed");
      setError(translateApiError(err, tError, t("emailBanner.sendFailed")));
    }
  };

  return (
    <div
      role="status"
      className="bg-yellow-50 dark:bg-yellow-900/20 border-b border-yellow-200 dark:border-yellow-800 px-4 py-2 text-center text-sm text-yellow-800 dark:text-yellow-200"
    >
      {state === "sent" ? (
        t("emailBanner.sent", { email: user.email ?? "" })
      ) : (
        <>
          {t("emailBanner.message")}{" "}
          <button
            type="button"
            onClick={resend}
            disabled={state === "sending"}
            className="font-medium underline underline-offset-2 hover:no-underline disabled:opacity-60"
          >
            {state === "sending" ? t("emailBanner.sending") : t("emailBanner.resend")}
          </button>
          {error && <span className="block mt-1">{error}</span>}
        </>
      )}
    </div>
  );
}
