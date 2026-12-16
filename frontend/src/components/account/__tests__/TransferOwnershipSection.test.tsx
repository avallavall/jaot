/**
 * The owner hands the organization over, which deleting their account now
 * asks for while other people use it.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/lib/api";

const listPossibleOwners = vi.fn();
const transferOwnership = vi.fn();
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: {
    listPossibleOwners: (...a: unknown[]) => listPossibleOwners(...a),
    transferOwnership: (...a: unknown[]) => transferOwnership(...a),
  },
}));

const updateUser = vi.fn();
const auth = { isOwner: true, organization: { id: "org_1", name: "Pons" }, updateUser };
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => auth }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import { TransferOwnershipSection } from "../TransferOwnershipSection";

const KEY = "workspace.accountData";
const EDDIE = { id: "usr_2", name: "Eddie", email: "eddie@example.com", has_password: true };

async function chooseAndSubmit(password: string) {
  const user = userEvent.setup();
  render(<TransferOwnershipSection />);
  await user.click(await screen.findByRole("combobox", { name: `${KEY}.transferTo` }));
  await user.click(await screen.findByRole("option", { name: /Eddie/ }));
  await user.type(screen.getByPlaceholderText(`${KEY}.deletePasswordPlaceholder`), password);
  await user.click(screen.getByRole("button", { name: `${KEY}.transferButton` }));
}

// jsdom has neither, and Radix Select calls both when it opens.
Element.prototype.hasPointerCapture = () => false;
Element.prototype.scrollIntoView = () => {};

describe("TransferOwnershipSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.isOwner = true;
    listPossibleOwners.mockResolvedValue([EDDIE]);
    transferOwnership.mockResolvedValue({ new_owner_id: "usr_2", new_owner_name: "Eddie" });
  });

  it("is not there for a member, and asks the server nothing", () => {
    auth.isOwner = false;
    const { container } = render(<TransferOwnershipSection />);
    expect(container).toBeEmptyDOMElement();
    expect(listPossibleOwners).not.toHaveBeenCalled();
  });

  it("transfers to the chosen member and stops treating this person as owner", async () => {
    await chooseAndSubmit("secret");
    expect(transferOwnership).toHaveBeenCalledWith("usr_2", "secret");
    expect(updateUser).toHaveBeenCalledWith({ is_org_owner: false });
  });

  it("shows why it was refused and keeps the form", async () => {
    transferOwnership.mockRejectedValue(
      new ApiError(403, "Invalid password", undefined, "organization.wrong_password"),
    );
    await chooseAndSubmit("nope");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "errors.codes.organization.wrong_password",
    );
    expect(updateUser).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: `${KEY}.transferButton` })).toBeEnabled();
  });

  it("says there is nobody to transfer to", async () => {
    listPossibleOwners.mockResolvedValue([]);
    render(<TransferOwnershipSection />);
    expect(await screen.findByText(`${KEY}.transferNobody`)).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});
