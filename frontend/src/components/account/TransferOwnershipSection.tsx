"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { KeyRound } from "lucide-react";
import { api } from "@/lib/api";
import { translateApiError } from "@/lib/errors";
import type { OrganizationMember } from "@/lib/types";
import { useAuth } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

/**
 * Hand the organization to another member. For its owner only. It sits above the
 * account deletion, whose refusal sends the owner here.
 *
 * An owner could delete their account and leave the organization to nobody: no
 * one in it could create a workspace or delete one again. The server now refuses
 * that while other people are active, and this is the step it asks for.
 */
export function TransferOwnershipSection() {
  const t = useTranslations("workspace.accountData");
  const tError = useTranslations("errors.codes");
  const { isOwner, organization, updateUser } = useAuth();
  const [members, setMembers] = useState<OrganizationMember[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [chosen, setChosen] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOwner) return;
    let cancelled = false;
    api
      .listPossibleOwners()
      .then((list) => {
        if (!cancelled) setMembers(list);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [isOwner]);

  if (!isOwner) return null;

  const transfer = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const { new_owner_name } = await api.transferOwnership(chosen, password);
      toast.success(t("transferred", { name: new_owner_name }));
      // This section, and every owner-only button in the app, goes with it.
      updateUser({ is_org_owner: false });
    } catch (err) {
      setError(translateApiError(err, tError, t("transferError")));
      setSaving(false);
    }
  };

  return (
    <div className="bg-card border rounded-lg p-6 mt-6" data-testid="transfer-ownership">
      <h3 className="text-lg font-semibold mb-2 flex items-center gap-2">
        <KeyRound className="w-4 h-4" aria-hidden="true" />
        {t("transferTitle")}
      </h3>
      <p className="text-sm text-muted-foreground mb-4">
        {t("transferDescription", { organization: organization?.name ?? "" })}
      </p>
      {loadFailed && (
        <p role="alert" className="text-sm text-destructive">
          {t("transferLoadError")}
        </p>
      )}
      {members?.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("transferNobody")}</p>
      )}
      {members && members.length > 0 && (
        <form onSubmit={transfer} className="space-y-3 max-w-md">
          <Select value={chosen} onValueChange={setChosen}>
            <SelectTrigger aria-label={t("transferTo")}>
              <SelectValue placeholder={t("transferChoose")} />
            </SelectTrigger>
            <SelectContent>
              {members.map((member) => (
                <SelectItem key={member.id} value={member.id}>
                  {member.name} ({member.email})
                  {!member.has_password && ` · ${t("transferNoPassword")}`}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input
            type="password"
            autoComplete="current-password"
            placeholder={t("deletePasswordPlaceholder")}
            aria-label={`${t("transferTitle")}: ${t("deletePasswordPlaceholder")}`}
            value={password}
            aria-invalid={error ? true : undefined}
            onChange={(e) => {
              setPassword(e.target.value);
              setError("");
            }}
          />
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" variant="outline" disabled={!chosen || !password || saving}>
            {saving ? t("transferring") : t("transferButton")}
          </Button>
        </form>
      )}
    </div>
  );
}
