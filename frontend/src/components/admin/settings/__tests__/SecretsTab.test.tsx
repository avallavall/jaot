/**
 * The Secrets tab says when a stored secret cannot be read.
 *
 * Secrets are encrypted with a key derived from the server's JWT_SECRET. After that
 * changes, a stored one counts as not set, and "Configured" would send the admin to
 * look for the problem anywhere but here.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { api, type RegistryEntry, type SettingValue } from "@/lib/api";
import { SecretsTab } from "../SecretsTab";

// The suite's next-intl mock renders the message key.
const T = "admin.settings";

const ENTRY: RegistryEntry = {
  key: "SMTP_PASSWORD",
  label: "SMTP Password",
  description: "SMTP authentication password",
  category: "secrets",
  setting_type: "str",
  min_value: null,
  max_value: null,
  unit: null,
  is_secret: true,
  is_readonly: false,
};

function stored(source: SettingValue["source"]): SettingValue {
  return {
    value: source === "db" || source === "env" ? "****" : "",
    env_default: "",
    is_modified: source !== "none",
    last_changed_by: null,
    last_changed_at: null,
    source,
  };
}

const renderTab = (source: SettingValue["source"]) =>
  render(<SecretsTab entries={[ENTRY]} values={{ SMTP_PASSWORD: stored(source) }} />);

describe("SecretsTab", () => {
  beforeEach(() => vi.restoreAllMocks());

  it.each([
    ["db", "configured"],
    ["env", "configuredEnv"],
    ["none", "notConfigured"],
  ] as const)("shows a secret from %s as %s, with no warning", (source, badge) => {
    renderTab(source);
    expect(screen.getByText(`${T}.${badge}`)).toBeInTheDocument();
    expect(screen.queryByText(`${T}.secrets.unreadableHelp`)).not.toBeInTheDocument();
  });

  it("says a secret cannot be read and has to be entered again", () => {
    renderTab("unreadable");
    expect(screen.getByText(`${T}.secrets.unreadable`)).toBeInTheDocument();
    expect(screen.getByText(`${T}.secrets.unreadableHelp`)).toBeInTheDocument();
    expect(screen.queryByText(`${T}.notConfigured`)).not.toBeInTheDocument();
  });

  it("stops saying it once a new value is saved", async () => {
    const save = vi.spyOn(api.admin, "updateSettings").mockResolvedValue({
      updated: ["SMTP_PASSWORD"],
      errors: {},
    });
    const user = userEvent.setup();
    renderTab("unreadable");

    await user.click(screen.getByRole("button", { name: `${T}.secrets.edit` }));
    await user.type(screen.getByPlaceholderText(`${T}.secrets.enterValue`), "typed-again");
    await user.click(screen.getByRole("button", { name: `${T}.secrets.save` }));

    await waitFor(() => expect(screen.getByText(`${T}.configured`)).toBeInTheDocument());
    expect(save).toHaveBeenCalledWith({ SMTP_PASSWORD: "typed-again" });
    expect(screen.queryByText(`${T}.secrets.unreadable`)).not.toBeInTheDocument();
  });
});
