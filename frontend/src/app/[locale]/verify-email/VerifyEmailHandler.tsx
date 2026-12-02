"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useTranslations } from "next-intl";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api } from "@/lib/api";
import { translateApiError } from "@/lib/errors";

export function VerifyEmailHandler() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const t = useTranslations("auth");
  const tError = useTranslations("errors.codes");

  const [status, setStatus] = useState<"loading" | "success" | "error">(
    token ? "loading" : "error"
  );
  const [message, setMessage] = useState(
    token ? "" : t("verifyEmail.invalidLink")
  );

  useEffect(() => {
    if (!token) return; // state already set by initializer -- just skip

    const verify = async () => {
      try {
        const result = await api.verifyEmail(token);
        // The API's `message` is English; the outcome is all this screen needs
        // from it, and the words come from the locale files either way.
        setStatus(result.success ? "success" : "error");
        if (!result.success) {
          setMessage(t("verifyEmail.defaultError"));
        } else if (result.email_changed && result.email) {
          // The link confirmed a new address asked for on My Profile.
          setMessage(t("verifyEmail.emailChanged", { email: result.email }));
        } else {
          setMessage(t("verifyEmail.defaultSuccess"));
        }
      } catch (err) {
        setStatus("error");
        // The API's `detail` is English by contract; render the error's code
        // instead, and the translated generic message when there is none.
        setMessage(translateApiError(err, tError, t("verifyEmail.verificationFailed")));
      }
    };

    verify();
  }, [token, t, tError]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md border-border shadow-lg">
        <CardHeader className="text-center space-y-2">
          <CardTitle className="text-3xl font-serif text-primary">
            {t("verifyEmail.brandName")}
          </CardTitle>
          <CardDescription className="text-muted-foreground">
            {t("verifyEmail.subtitle")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {status === "loading" && (
            <div className="text-center py-8">
              <div className="text-muted-foreground">
                {t("verifyEmail.verifying")}
              </div>
            </div>
          )}

          {status === "success" && (
            <div className="space-y-4">
              <div className="p-4 text-sm text-green-700 dark:text-green-300 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-md">
                {message}
              </div>
              <p className="text-center text-sm text-muted-foreground">
                <Link
                  href="/studio"
                  className="text-primary hover:underline"
                >
                  {t("verifyEmail.continueToDashboard")}
                </Link>
              </p>
            </div>
          )}

          {status === "error" && (
            <div className="space-y-4">
              <div className="p-4 text-sm text-destructive bg-destructive/10 border border-destructive/20 rounded-md">
                {message}
              </div>
              <p className="text-center text-sm text-muted-foreground">
                <Link
                  href="/login"
                  className="text-primary hover:underline"
                >
                  {t("verifyEmail.goToLogin")}
                </Link>
              </p>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
