/**
 * A member leaves a workspace and the owner deletes it, from the page.
 * The API could delete one and nothing offered it; nobody could leave.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/lib/api";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const deleteWorkspace = vi.fn();
const leaveWorkspace = vi.fn();
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: {
    deleteWorkspace: (...a: unknown[]) => deleteWorkspace(...a),
    leaveWorkspace: (...a: unknown[]) => leaveWorkspace(...a),
  },
}));

const setActiveWorkspace = vi.fn();
const auth = { isOwner: false, activeWorkspaceId: "wks_1", setActiveWorkspace };
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => auth }));

const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

import { WorkspaceDangerZone } from "../WorkspaceDangerZone";

const KEY = "workspace.workspaceDetail";

async function confirm(action: "leave" | "delete") {
  const user = userEvent.setup();
  render(<WorkspaceDangerZone workspaceId="wks_1" workspaceName="Blending" />);
  await user.click(screen.getByRole("button", { name: `${KEY}.${action}Button` }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: `${KEY}.${action}Button` }));
}

describe("WorkspaceDangerZone", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.isOwner = false;
    auth.activeWorkspaceId = "wks_1";
    deleteWorkspace.mockResolvedValue(undefined);
    leaveWorkspace.mockResolvedValue(undefined);
  });

  it("lets a member leave, and drops the workspace they were working in", async () => {
    await confirm("leave");

    expect(leaveWorkspace).toHaveBeenCalledWith("wks_1");
    expect(deleteWorkspace).not.toHaveBeenCalled();
    expect(setActiveWorkspace).toHaveBeenCalledWith(null);
    expect(push).toHaveBeenCalledWith("/workspace/workspaces");
  });

  it("offers the owner to delete it, and not to leave", async () => {
    auth.isOwner = true;
    await confirm("delete");

    expect(deleteWorkspace).toHaveBeenCalledWith("wks_1");
    expect(leaveWorkspace).not.toHaveBeenCalled();
  });

  it("does nothing until the person confirms", async () => {
    const user = userEvent.setup();
    render(<WorkspaceDangerZone workspaceId="wks_1" workspaceName="Blending" />);
    await user.click(screen.getByRole("button", { name: `${KEY}.leaveButton` }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "common.cancel" }),
    );
    expect(leaveWorkspace).not.toHaveBeenCalled();
  });

  it("stays on the page and says why when the server refuses", async () => {
    leaveWorkspace.mockRejectedValue(
      new ApiError(400, "owner", undefined, "workspace.owner_cannot_leave"),
    );
    await confirm("leave");

    expect(toast.error).toHaveBeenCalledWith("errors.codes.workspace.owner_cannot_leave");
    expect(push).not.toHaveBeenCalled();
    expect(setActiveWorkspace).not.toHaveBeenCalled();
  });

  it("keeps another active workspace", async () => {
    auth.activeWorkspaceId = "wks_other";
    await confirm("leave");
    expect(setActiveWorkspace).not.toHaveBeenCalled();
  });
});
