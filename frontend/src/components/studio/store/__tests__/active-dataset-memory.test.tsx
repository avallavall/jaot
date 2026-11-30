import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";
import React from "react";

/**
 * "Use" on a dataset lasted until the next reload: the JModel lens then fell
 * back to "No dataset" and the Solve tab solved the bare model (full-site
 * browser test, 2026-09-25). The choice is now remembered per model in this
 * browser and put back on load — but only while that dataset still exists.
 */

const { getProject, listProjectDatasets } = vi.hoisted(() => ({
  getProject: vi.fn(),
  listProjectDatasets: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ api: { getProject, listProjectDatasets } }));

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ activeWorkspaceId: undefined }),
}));

vi.mock("@/hooks/useBuilderStore", () => ({
  useBuilderStore: Object.assign(() => ({ nodes: [], edges: [] }), {
    getState: () => ({ nodes: [], edges: [], reset: vi.fn(), setDocument: vi.fn() }),
    setState: vi.fn(),
  }),
}));

// The workspace hooks talk to the network and the canvas; none of them decides
// what this test asserts.
vi.mock("../useCanvasBridge", () => ({ useCanvasBridge: () => {} }));
vi.mock("../useAutosave", () => ({ useAutosave: () => {} }));
vi.mock("../useSolveSession", () => ({ useSolveSession: () => {} }));
vi.mock("../useActiveDatasetCompile", () => ({ useActiveDatasetCompile: () => {} }));
vi.mock("../../assistant/StudioAssistantProvider", () => ({
  StudioAssistantProvider: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("../../explain/ModelExplanationProvider", () => ({
  ModelExplanationProvider: ({ children }: { children: React.ReactNode }) => children,
}));

import { recallActiveDataset, rememberActiveDataset } from "../active-dataset-memory";
import { createModelProjectStore, type ModelProjectStore } from "../createModelProjectStore";
import { ModelProjectStoreProvider } from "../ModelProjectStoreProvider";
import { useModelProjectStore, useModelProjectStoreApi } from "../useModelProjectStore";

const KEY = (modelId: string) => `jaot.studio.activeDataset.${modelId}`;

const PROJECT = {
  id: "mp_routes",
  name: "Routes",
  status: "draft",
  draft_model_json: null,
  draft_canvas_json: null,
  draft_dsl_source: "",
  draft_lock_version: 1,
  draft_matches_head: true,
};

const dataset = (id: string, name: string) => ({
  id,
  model_project_id: "mp_routes",
  name,
  created_at: "2026-11-30T00:00:00Z",
  updated_at: "2026-11-30T00:00:00Z",
});

describe("remembering a model's dataset in this browser", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("gives back what was remembered, per model", () => {
    rememberActiveDataset("mp_a", { id: "ds_1", name: "Winter" });
    rememberActiveDataset("mp_b", { id: "ds_2", name: "Summer" });

    expect(recallActiveDataset("mp_a")).toEqual({ id: "ds_1", name: "Winter" });
    expect(recallActiveDataset("mp_b")).toEqual({ id: "ds_2", name: "Summer" });
    expect(recallActiveDataset("mp_c")).toBeNull();
  });

  it("forgets the choice when it is cleared", () => {
    rememberActiveDataset("mp_a", { id: "ds_1", name: "Winter" });
    rememberActiveDataset("mp_a", null);

    expect(recallActiveDataset("mp_a")).toBeNull();
    expect(localStorage.getItem(KEY("mp_a"))).toBeNull();
  });

  it("never remembers anything for a model that is not saved yet", () => {
    rememberActiveDataset("new", { id: "ds_1", name: "Winter" });
    rememberActiveDataset("", { id: "ds_1", name: "Winter" });

    expect(localStorage.length).toBe(0);
    expect(recallActiveDataset("new")).toBeNull();
    expect(recallActiveDataset("")).toBeNull();
  });

  it("reads a damaged or foreign value as nothing remembered", () => {
    localStorage.setItem(KEY("mp_a"), "{not json");
    expect(recallActiveDataset("mp_a")).toBeNull();

    localStorage.setItem(KEY("mp_a"), JSON.stringify({ id: 7, name: "Winter" }));
    expect(recallActiveDataset("mp_a")).toBeNull();

    localStorage.setItem(KEY("mp_a"), JSON.stringify(["ds_1", "Winter"]));
    expect(recallActiveDataset("mp_a")).toBeNull();
  });

  it("keeps working when the browser refuses storage", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });

    expect(() => rememberActiveDataset("mp_a", { id: "ds_1", name: "Winter" })).not.toThrow();
    expect(recallActiveDataset("mp_a")).toBeNull();
  });
});

describe("the store remembers the dataset it is given", () => {
  const store = () =>
    createModelProjectStore({
      modelId: "mp_routes",
      name: "Routes",
      problem: { variables: [], objective: { sense: "minimize", expression: "0" }, constraints: [] },
    });

  it("remembers a dataset picked with Use, and forgets it when it is unpicked", () => {
    const s = store();

    s.getState().setActiveDataset({ id: "ds_1", name: "Winter" });
    expect(recallActiveDataset("mp_routes")).toEqual({ id: "ds_1", name: "Winter" });

    s.getState().setActiveDataset(null);
    expect(recallActiveDataset("mp_routes")).toBeNull();
  });
});

/** Shows the active dataset, and hands the test the store. */
function Probe({ onStore }: { onStore?: (store: ModelProjectStore) => void }) {
  const active = useModelProjectStore((s) => s.activeDataset);
  const api = useModelProjectStoreApi();
  onStore?.(api);
  return <div data-testid="active">{active ? active.name : "none"}</div>;
}

describe("opening a model puts its dataset back", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getProject.mockResolvedValue(PROJECT);
  });

  it("selects the remembered dataset when it still exists", async () => {
    rememberActiveDataset("mp_routes", { id: "ds_1", name: "Winter" });
    // Renamed since: the list's name wins over the remembered one.
    listProjectDatasets.mockResolvedValue([
      dataset("ds_0", "Spring"),
      dataset("ds_1", "Winter 2026"),
    ]);

    render(
      <ModelProjectStoreProvider modelId="mp_routes">
        <Probe />
      </ModelProjectStoreProvider>,
    );

    await waitFor(() => expect(screen.getByTestId("active")).toHaveTextContent("Winter 2026"));
    expect(listProjectDatasets).toHaveBeenCalledWith("mp_routes");
    expect(recallActiveDataset("mp_routes")).toEqual({ id: "ds_1", name: "Winter 2026" });
  });

  it("forgets a dataset that was deleted since, and opens on no dataset", async () => {
    rememberActiveDataset("mp_routes", { id: "ds_gone", name: "Old" });
    listProjectDatasets.mockResolvedValue([dataset("ds_0", "Spring")]);

    render(
      <ModelProjectStoreProvider modelId="mp_routes">
        <Probe />
      </ModelProjectStoreProvider>,
    );

    await waitFor(() => expect(recallActiveDataset("mp_routes")).toBeNull());
    expect(screen.getByTestId("active")).toHaveTextContent("none");
  });

  it("does not ask for the list when nothing was remembered", async () => {
    render(
      <ModelProjectStoreProvider modelId="mp_routes">
        <Probe />
      </ModelProjectStoreProvider>,
    );

    await waitFor(() => expect(getProject).toHaveBeenCalled());
    // Let the load settle before asserting the absence of the second call.
    await act(async () => {});
    expect(listProjectDatasets).not.toHaveBeenCalled();
    expect(screen.getByTestId("active")).toHaveTextContent("none");
  });

  it("opens on no dataset when the list cannot be read, and keeps the memory", async () => {
    rememberActiveDataset("mp_routes", { id: "ds_1", name: "Winter" });
    listProjectDatasets.mockRejectedValue({ status: 500 });

    render(
      <ModelProjectStoreProvider modelId="mp_routes">
        <Probe />
      </ModelProjectStoreProvider>,
    );

    await waitFor(() => expect(listProjectDatasets).toHaveBeenCalled());
    await act(async () => {});
    expect(screen.getByTestId("active")).toHaveTextContent("none");
    // A failed read proves nothing about the dataset: try again next time.
    expect(recallActiveDataset("mp_routes")).toEqual({ id: "ds_1", name: "Winter" });
  });

  it("leaves a dataset the user picked while the list was loading", async () => {
    rememberActiveDataset("mp_routes", { id: "ds_1", name: "Winter" });
    let answer: (rows: ReturnType<typeof dataset>[]) => void = () => {};
    listProjectDatasets.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );
    let store: ModelProjectStore | null = null;

    render(
      <ModelProjectStoreProvider modelId="mp_routes">
        <Probe onStore={(s) => (store = s)} />
      </ModelProjectStoreProvider>,
    );

    await waitFor(() => expect(listProjectDatasets).toHaveBeenCalled());
    act(() => store!.getState().setActiveDataset({ id: "ds_0", name: "Spring" }));
    await act(async () => {
      answer([dataset("ds_0", "Spring"), dataset("ds_1", "Winter")]);
    });

    expect(screen.getByTestId("active")).toHaveTextContent("Spring");
    expect(recallActiveDataset("mp_routes")).toEqual({ id: "ds_0", name: "Spring" });
  });
});
