/**
 * The confirm button of the shared dialog names its action.
 *
 * Member removal, API keys, triggers and schedules asked "Are you sure?" over
 * a button that said "Accept" (full-site browser test, 2026-09-25). A
 * destructive action behind "Accept" is easy to press by mistake. Both confirm
 * helpers take the label; "Accept" is only the fallback.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, act } from "@testing-library/react";
import React from "react";

vi.mock("next-intl", () => ({
  useTranslations: (ns: string) => (key: string) => `${ns}.${key}`,
}));

import { useDialog } from "../dialog-custom";

type Dialog = ReturnType<typeof useDialog>;

function Harness({ onReady }: { onReady: (d: Dialog) => void }) {
  const dialog = useDialog();
  onReady(dialog);
  return <dialog.DialogComponent />;
}

function mount(): { current: Dialog } {
  const ref = {} as { current: Dialog };
  render(<Harness onReady={(d) => (ref.current = d)} />);
  return ref;
}

describe("the shared confirm dialog", () => {
  it("labels the callback confirm with the action it was given", () => {
    const ref = mount();

    act(() => ref.current.confirmCallback("Remove Max?", vi.fn(), "Remove member", "Remove"));

    expect(screen.getByRole("button", { name: "Remove" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /accept/i })).not.toBeInTheDocument();
  });

  it("labels the promise confirm with the action it was given", () => {
    const ref = mount();

    act(() => {
      void ref.current.confirm("Delete this key?", "Delete API key", "Delete");
    });

    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("falls back to Accept when no action is named", () => {
    const ref = mount();

    act(() => ref.current.confirmCallback("Go on?", vi.fn()));

    expect(screen.getByRole("button", { name: "common.accept" })).toBeInTheDocument();
  });
});
