"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { AlertTriangle, LogOut, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { translateApiError } from "@/lib/errors";
import { useAuth } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { useDialog } from "@/components/ui/dialog-custom";

interface WorkspaceDangerZoneProps {
  workspaceId: string;
  workspaceName: string;
}

/**
 * The way out of a workspace: a member leaves it, the organization owner deletes
 * it. The API could do the second and nothing offered it; the first did not exist.
 *
 * Exactly one of the two applies. The owner opens every workspace of the
 * organization without being a member, so leaving would change nothing, and the
 * server refuses it. Deleting is the owner's alone, even for a workspace admin.
 */
export function WorkspaceDangerZone({ workspaceId, workspaceName }: WorkspaceDangerZoneProps) {
  const t = useTranslations("workspace.workspaceDetail");
  const tError = useTranslations("errors.codes");
  const { isOwner, activeWorkspaceId, setActiveWorkspace } = useAuth();
  const router = useRouter();
  const dialog = useDialog();
  const [busy, setBusy] = useState(false);

  const action = isOwner ? "delete" : "leave";

  const run = async () => {
    setBusy(true);
    try {
      if (isOwner) await api.deleteWorkspace(workspaceId);
      else await api.leaveWorkspace(workspaceId);
    } catch (err) {
      toast.error(translateApiError(err, tError, t(`${action}Error`)));
      setBusy(false);
      return;
    }
    // Before leaving the page: every list asks for the active workspace's rows,
    // and this one no longer answers.
    if (activeWorkspaceId === workspaceId) setActiveWorkspace(null);
    toast.success(t(isOwner ? "deleted" : "left", { name: workspaceName }));
    router.push("/workspace/workspaces");
  };

  const ask = () =>
    dialog.confirmCallback(
      t(`${action}Confirm`, { name: workspaceName }),
      () => void run(),
      t(`${action}Title`),
      t(`${action}Button`),
    );

  const Icon = isOwner ? Trash2 : LogOut;
  return (
    <section
      className="max-w-lg mt-8 p-4 border border-destructive/30 rounded-lg"
      data-testid="workspace-danger-zone"
    >
      <h2 className="flex items-center gap-2 mb-2 font-medium text-destructive">
        <AlertTriangle className="w-4 h-4" aria-hidden="true" />
        {t(`${action}Title`)}
      </h2>
      <p className="text-sm text-muted-foreground mb-4">{t(`${action}Description`)}</p>
      <Button variant="destructive" size="sm" disabled={busy} onClick={ask}>
        <Icon className="w-4 h-4 mr-2" aria-hidden="true" />
        {t(`${action}Button`)}
      </Button>
      <dialog.DialogComponent />
    </section>
  );
}
