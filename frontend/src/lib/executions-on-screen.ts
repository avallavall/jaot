import { useEffect } from "react";

/**
 * The runs whose result the reader is looking at right now, counted because two
 * components can show the same one.
 *
 * A module and not a context: the bell lives in the shell, outside the provider of
 * every page that shows a run, and nothing has to re-render when this changes. It
 * is read once, when a notification arrives.
 */
const onScreen = new Map<string, number>();

export function isExecutionOnScreen(executionId: unknown): boolean {
  return typeof executionId === "string" && onScreen.has(executionId);
}

/** Marks a run as on screen for as long as the calling component is mounted. */
export function useExecutionOnScreen(executionId: string | null | undefined): void {
  useEffect(() => {
    if (!executionId) return;
    onScreen.set(executionId, (onScreen.get(executionId) ?? 0) + 1);
    return () => {
      const left = (onScreen.get(executionId) ?? 1) - 1;
      if (left > 0) onScreen.set(executionId, left);
      else onScreen.delete(executionId);
    };
  }, [executionId]);
}
