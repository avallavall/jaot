/**
 * An account an administrator creates gets an invitation to choose a password
 * (UX plan 2026-09-25, item 21). It had no password and no way to get one:
 * "Forgot password" sends nothing to an account without a password.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { getUsers, getOrganizations, createUser, sendInvitation, request, toast } = vi.hoisted(
  () => ({
    getUsers: vi.fn(),
    getOrganizations: vi.fn(),
    createUser: vi.fn(),
    sendInvitation: vi.fn(),
    request: vi.fn(),
    toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() },
  }),
);

vi.mock("next-intl", () => ({
  useTranslations: (ns: string) => {
    const t = (key: string, values?: Record<string, unknown>) =>
      `${ns}.${key}${values ? ` ${JSON.stringify(values)}` : ""}`;
    return Object.assign(t, { rich: t, has: () => true });
  },
  useLocale: () => "en",
}));

vi.mock("@/lib/api", () => ({
  api: { admin: { getUsers, getOrganizations, createUser, sendInvitation }, request },
}));

vi.mock("sonner", () => ({ toast }));

import UsersPage from "../page";

const BASE = {
  organization_id: "org_1",
  role: "member",
  is_active: true,
  created_at: "2026-09-01T10:00:00Z",
  last_login_at: null,
  updated_at: "2026-09-01T10:00:00Z",
};
const INVITED = { ...BASE, id: "usr_new", name: "New", email: "new@example.com", has_password: false };
const ACTIVE = { ...BASE, id: "usr_ada", name: "Ada", email: "ada@example.com", has_password: true };

describe("the invitation an administrator's new user gets", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getOrganizations.mockResolvedValue({ items: [{ id: "org_1", name: "Org" }] });
    getUsers.mockResolvedValue({ items: [INVITED, ACTIVE], total: 2, pages: 1 });
  });

  it("offers Send invitation only for an account with no password", async () => {
    render(<UsersPage />);

    const buttons = await screen.findAllByRole("button", { name: "admin.users.sendInvitation" });
    expect(buttons).toHaveLength(1);
  });

  it("sends it again and says where it went", async () => {
    sendInvitation.mockResolvedValue({ sent: true, email: "new@example.com" });
    const user = userEvent.setup();
    render(<UsersPage />);

    await user.click(await screen.findByRole("button", { name: "admin.users.sendInvitation" }));

    expect(sendInvitation).toHaveBeenCalledWith("usr_new");
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith(
        'admin.users.invitationSent {"email":"new@example.com"}',
      ),
    );
  });

  it("warns when the mail server refused the invitation", async () => {
    sendInvitation.mockResolvedValue({ sent: false, email: "new@example.com" });
    const user = userEvent.setup();
    render(<UsersPage />);

    await user.click(await screen.findByRole("button", { name: "admin.users.sendInvitation" }));

    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith("admin.users.invitationNotSent"));
  });

  it("says after creating an account that the invitation went out", async () => {
    createUser.mockResolvedValue({ ...INVITED, invitation_sent: true });
    const user = userEvent.setup();
    render(<UsersPage />);

    await user.click(await screen.findByRole("button", { name: "admin.users.newUser" }));
    await user.selectOptions(screen.getByLabelText("admin.users.organizationLabel"), "org_1");
    await user.type(screen.getByLabelText("admin.users.nameLabel"), "New");
    const email = screen.getByLabelText("admin.users.emailLabel");
    expect(email).toBeRequired();
    await user.type(email, "new@example.com");
    await user.click(screen.getByRole("button", { name: "admin.users.create" }));

    await waitFor(() =>
      expect(createUser).toHaveBeenCalledWith(
        expect.objectContaining({ email: "new@example.com", organization_id: "org_1" }),
      ),
    );
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith(
        'admin.users.invitationSent {"email":"new@example.com"}',
      ),
    );
  });
});
