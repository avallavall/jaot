import React from "react";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";

/**
 * "Commit…" opened its dialog for a draft identical to the last version, and
 * the commit came back as a no-op (full-site browser test, 2026-09-25).
 *
 * The button is off when nothing changed: no edit in this tab (`headDirty`)
 * and the server said on load that the draft is the HEAD version
 * (`draftMatchesHead`). Either one alone is not enough: `headDirty` starts
 * false on every load, even over work autosaved in an earlier session.
 */

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, values?: Record<string, unknown>) =>
    values ? `${key} ${JSON.stringify(values)}` : key,
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ activeWorkspaceId: undefined }),
}));

vi.mock("@/lib/api", () => ({
  api: {
    listProjectVersions: vi.fn().mockResolvedValue([{ id: "v3", sequence: 3 }]),
    restoreProjectVersion: vi.fn(),
  },
}));

const storeState = {
  modelId: "mp_test",
  headDirty: false,
  draftMatchesHead: true,
  parseErrors: {} as Record<string, boolean>,
};

vi.mock("../../store/useModelProjectStore", () => ({
  useModelProjectStore: (selector: (s: typeof storeState) => unknown) => selector(storeState),
  useModelProjectStoreApi: () => ({ getState: () => storeState }),
}));

vi.mock("@/hooks/useBuilderStore", () => ({
  useBuilderStore: Object.assign(() => ({ nodes: [], edges: [] }), {
    getState: () => ({ nodes: [], edges: [], reset: vi.fn(), setDocument: vi.fn() }),
    setState: vi.fn(),
  }),
}));

const commitDialogOpen = vi.fn();
vi.mock("../CommitDialog", () => ({
  CommitDialog: ({ open }: { open: boolean }) => {
    commitDialogOpen(open);
    return null;
  },
}));
vi.mock("../VersionSelector", () => ({ VersionSelector: () => null }));
vi.mock("../VersionHistoryDrawer", () => ({ VersionHistoryDrawer: () => null }));
vi.mock("@/components/ui/help-tooltip", () => ({ HelpTooltip: () => null }));

import { VersionControls } from "../VersionControls";

describe("the Commit button", () => {
  beforeEach(() => {
    storeState.headDirty = false;
    storeState.draftMatchesHead = true;
    storeState.parseErrors = {};
    commitDialogOpen.mockClear();
  });

  it("is off, and says why, when the draft is the last version", async () => {
    render(<VersionControls />);

    const button = screen.getByTestId("studio-commit");
    expect(button).toBeDisabled();
    await waitFor(() =>
      expect(button).toHaveAttribute("title", 'commitNothingChanged {"sequence":3}'),
    );
  });

  it("is on after an edit in this tab", () => {
    storeState.headDirty = true;
    render(<VersionControls />);

    expect(screen.getByTestId("studio-commit")).toBeEnabled();
  });

  it("is on when the loaded draft already differs from the last version", () => {
    // Work autosaved in an earlier session: nothing edited in this tab yet.
    storeState.draftMatchesHead = false;
    render(<VersionControls />);

    expect(screen.getByTestId("studio-commit")).toBeEnabled();
  });

  it("does not open the dialog from Ctrl+S when there is nothing to commit", () => {
    render(<VersionControls />);

    fireEvent.keyDown(window, { key: "s", ctrlKey: true });

    expect(commitDialogOpen).not.toHaveBeenCalledWith(true);
  });

  it("opens the dialog from Ctrl+S when there is work", () => {
    storeState.headDirty = true;
    render(<VersionControls />);

    fireEvent.keyDown(window, { key: "s", ctrlKey: true });

    expect(commitDialogOpen).toHaveBeenLastCalledWith(true);
  });
});
