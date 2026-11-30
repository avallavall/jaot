/**
 * Which dataset a model was last compiled against, remembered per model in
 * this browser.
 *
 * "Use" on a dataset lasted until the next reload, and the JModel lens then
 * fell back to "No dataset" (full-site browser test, 2026-09-25). This is a
 * per-viewer convenience, so it lives in localStorage. Every access is
 * wrapped: storage can be missing or refuse (private windows, blocked site
 * data), and the studio must work the same without it.
 */

export interface RememberedDataset {
  id: string;
  name: string;
}

const key = (modelId: string): string => `jaot.studio.activeDataset.${modelId}`;

export function rememberActiveDataset(modelId: string, dataset: RememberedDataset | null): void {
  if (!modelId || modelId === "new") return;
  try {
    if (dataset) {
      window.localStorage.setItem(key(modelId), JSON.stringify({ id: dataset.id, name: dataset.name }));
    } else {
      window.localStorage.removeItem(key(modelId));
    }
  } catch {
    // Storage refused: the choice lasts until the reload, as it always did.
  }
}

export function recallActiveDataset(modelId: string): RememberedDataset | null {
  if (!modelId || modelId === "new") return null;
  try {
    const raw = window.localStorage.getItem(key(modelId));
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (
      parsed &&
      typeof parsed === "object" &&
      typeof (parsed as RememberedDataset).id === "string" &&
      typeof (parsed as RememberedDataset).name === "string"
    ) {
      return { id: (parsed as RememberedDataset).id, name: (parsed as RememberedDataset).name };
    }
    return null;
  } catch {
    return null;
  }
}
