"use client";

import { useState } from "react";
import { KeyRound, Mail } from "lucide-react";
import { useTranslations } from "next-intl";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import { translateApiError } from "@/lib/errors";
import { getPasswordStrength, isPasswordTooSimple } from "@/lib/password-strength";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Outcome = { kind: "success" | "error"; text: string } | null;

function OutcomeMessage({ outcome }: { outcome: Outcome }) {
  if (!outcome) return null;
  return outcome.kind === "success" ? (
    <p
      role="status"
      className="p-3 text-sm text-green-700 dark:text-green-300 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-md"
    >
      {outcome.text}
    </p>
  ) : (
    <p
      role="alert"
      className="p-3 text-sm text-destructive bg-destructive/10 border border-destructive/20 rounded-md"
    >
      {outcome.text}
    </p>
  );
}

/** Change the password while signed in. It used to need a sign-out and "Forgot password". */
function ChangePasswordForm() {
  const t = useTranslations("workspace.accountSecurity");
  const tAuth = useTranslations("auth");
  const tError = useTranslations("errors.codes");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>(null);

  const strength = newPassword ? getPasswordStrength(newPassword) : null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setOutcome(null);
    if (newPassword !== confirmPassword) {
      setOutcome({ kind: "error", text: t("passwordsNoMatch") });
      return;
    }
    // The same rules the server applies (app/schemas/auth.py).
    if (newPassword.length < 12) {
      setOutcome({ kind: "error", text: t("passwordMinLength") });
      return;
    }
    if (isPasswordTooSimple(newPassword)) {
      setOutcome({ kind: "error", text: t("passwordTooSimple") });
      return;
    }
    setSaving(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setOutcome({ kind: "success", text: t("passwordChanged") });
    } catch (err) {
      setOutcome({ kind: "error", text: translateApiError(err, tError, t("passwordChangeFailed")) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="p-4 border rounded-lg space-y-3" aria-label={t("passwordTitle")}>
      <div className="font-medium flex items-center gap-2">
        <KeyRound className="w-4 h-4" />
        {t("passwordTitle")}
      </div>
      <p className="text-sm text-muted-foreground">{t("passwordDescription")}</p>
      <div className="space-y-1">
        <Label htmlFor="account-current-password">{t("currentPassword")}</Label>
        <Input
          id="account-current-password"
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          required
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="account-new-password">{t("newPassword")}</Label>
        <Input
          id="account-new-password"
          type="password"
          autoComplete="new-password"
          placeholder={t("newPasswordPlaceholder")}
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          required
          minLength={12}
        />
        {strength && (
          <p
            className={`text-xs ${
              strength.level === "weak"
                ? "text-red-500"
                : strength.level === "fair"
                  ? "text-yellow-500"
                  : "text-green-500"
            }`}
          >
            {tAuth(`passwordStrength.${strength.level}`)}
          </p>
        )}
      </div>
      <div className="space-y-1">
        <Label htmlFor="account-confirm-password">{t("confirmPassword")}</Label>
        <Input
          id="account-confirm-password"
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          required
          minLength={12}
        />
      </div>
      <OutcomeMessage outcome={outcome} />
      <Button type="submit" disabled={saving || !currentPassword || !newPassword}>
        {saving ? t("saving") : t("changePassword")}
      </Button>
    </form>
  );
}

/**
 * Change the email address while signed in.
 *
 * Nothing changes on submit: the new address gets a link, and the account moves
 * to it when someone opens that link. The current address is told.
 */
function ChangeEmailForm() {
  const t = useTranslations("workspace.accountSecurity");
  const tError = useTranslations("errors.codes");
  const { user } = useAuth();

  const [newEmail, setNewEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setOutcome(null);
    setSaving(true);
    const target = newEmail.trim();
    try {
      const result = await api.requestEmailChange(target, currentPassword);
      if (result.sent) {
        setNewEmail("");
        setCurrentPassword("");
        setOutcome({ kind: "success", text: t("emailLinkSent", { email: target }) });
      } else {
        setOutcome({ kind: "error", text: t("emailNotSent") });
      }
    } catch (err) {
      setOutcome({ kind: "error", text: translateApiError(err, tError, t("emailChangeFailed")) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="p-4 border rounded-lg space-y-3" aria-label={t("emailTitle")}>
      <div className="font-medium flex items-center gap-2">
        <Mail className="w-4 h-4" />
        {t("emailTitle")}
      </div>
      {user?.email && (
        <p className="text-sm text-muted-foreground">
          {t("currentEmail", { email: user.email })}{" "}
          {user.email_verified === false ? t("notVerified") : null}
        </p>
      )}
      <p className="text-sm text-muted-foreground">{t("emailDescription")}</p>
      <div className="space-y-1">
        <Label htmlFor="account-new-email">{t("newEmail")}</Label>
        <Input
          id="account-new-email"
          type="email"
          autoComplete="email"
          value={newEmail}
          onChange={(e) => setNewEmail(e.target.value)}
          required
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="account-email-password">{t("currentPassword")}</Label>
        <Input
          id="account-email-password"
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          required
        />
      </div>
      <OutcomeMessage outcome={outcome} />
      <Button type="submit" disabled={saving || !newEmail.trim() || !currentPassword}>
        {saving ? t("saving") : t("changeEmail")}
      </Button>
    </form>
  );
}

/** "Sign-in and security" on My Profile: the password and the email address. */
export function AccountSecuritySection() {
  const t = useTranslations("workspace.accountSecurity");
  return (
    <div className="bg-card border rounded-lg p-6 mt-6">
      <h3 className="text-lg font-semibold mb-2">{t("title")}</h3>
      <p className="text-sm text-muted-foreground mb-4">{t("description")}</p>
      <div className="space-y-4">
        <ChangePasswordForm />
        <ChangeEmailForm />
      </div>
    </div>
  );
}
