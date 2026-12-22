/**
 * The bell had no test at all, which is why it went unnoticed that it never
 * fetched anything for a browser login.
 *
 * It gated every call on a `jaot_api_key` in localStorage, but the web app
 * authenticates with HttpOnly cookies — that key is absent for every login
 * through the UI, so the guard returned early forever: no badge, no list, no
 * toast, however many notifications the API held. The first test below fails
 * against that version (localStorage is deliberately left empty), which is
 * exactly the production configuration it could not handle.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { useExecutionOnScreen } from "@/lib/executions-on-screen";

const getNotifications = vi.fn();
const markAsRead = vi.fn();
const markAllAsRead = vi.fn();

vi.mock("@/lib/api", () => ({
  api: {
    getNotifications: (...args: unknown[]) => getNotifications(...args),
    markAsRead: (...args: unknown[]) => markAsRead(...args),
    markAllAsRead: (...args: unknown[]) => markAllAsRead(...args),
  },
}));

const useAuthMock = vi.fn();
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => useAuthMock(),
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

const NOTIFICATION = {
  id: "ntf_1",
  type: "execution_completed",
  title: "Execution Completed",
  message: "Your optimization 'Plant mix' completed successfully. Objective value: 108.0000",
  is_read: false,
  created_at: new Date().toISOString(),
};

describe("NotificationBell", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Production shape for a cookie session: nothing in localStorage at all.
    localStorage.clear();
    useAuthMock.mockReturnValue({ isAuthenticated: true, user: { id: "usr_1" }, isLoading: false });
    getNotifications.mockResolvedValue({ items: [NOTIFICATION], unread_count: 1 });
  });

  it("fetches and shows the unread badge for a cookie-authenticated user", async () => {
    render(<NotificationBell />);

    await waitFor(() => expect(getNotifications).toHaveBeenCalled());
    // The badge is the only place the count reaches the user's eye.
    expect(await screen.findByText("1")).toBeInTheDocument();
  });

  it("lists the notification when the bell is opened", async () => {
    render(<NotificationBell />);
    await waitFor(() => expect(getNotifications).toHaveBeenCalled());

    // The next-intl mock echoes "<namespace>.<key>", so match on the key path.
    await userEvent.click(screen.getByRole("button", { name: /notifications\.title/ }));

    expect(await screen.findByText("Execution Completed")).toBeInTheDocument();
    expect(screen.queryByText(/notifications\.noNotifications/)).not.toBeInTheDocument();
  });

  it("offers no 'view all' footer, because there is no notifications page", async () => {
    // The footer linked to /workspace/notifications, which does not exist — it 404'd
    // the moment the list stopped being empty and the button became reachable.
    // If someone brings it back, build the page first and update this test.
    render(<NotificationBell />);
    await waitFor(() => expect(getNotifications).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: /notifications\.title/ }));

    await screen.findByText("Execution Completed");
    expect(screen.queryByText(/notifications\.viewAll/)).not.toBeInTheDocument();
  });

  it("does not call the API when there is no session", async () => {
    useAuthMock.mockReturnValue({ isAuthenticated: false, user: null, isLoading: false });

    render(<NotificationBell />);

    await waitFor(() => expect(screen.getByRole("button")).toBeInTheDocument());
    expect(getNotifications).not.toHaveBeenCalled();
  });

  it("starts fetching once the session resolves after mount", async () => {
    // The auth context resolves asynchronously; a bell mounted before it lands
    // must still fetch when it arrives.
    useAuthMock.mockReturnValue({ isAuthenticated: false, user: null, isLoading: true });
    const { rerender } = render(<NotificationBell />);
    expect(getNotifications).not.toHaveBeenCalled();

    useAuthMock.mockReturnValue({ isAuthenticated: true, user: { id: "usr_1" }, isLoading: false });
    rerender(<NotificationBell />);

    await waitFor(() => expect(getNotifications).toHaveBeenCalled());
  });
});

/** Stands for any page that shows the result of a run. */
function ResultOf({ executionId }: { executionId: string }) {
  useExecutionOnScreen(executionId);
  return null;
}

describe("the toast of a finished run", () => {
  const finished = (executionId: string) => ({
    ...NOTIFICATION,
    id: `ntf_${executionId}`,
    data: { execution_id: executionId },
  });

  /** One poll with nothing new, then one that brings these notifications. */
  async function arrive(page: React.ReactNode, ...items: ReturnType<typeof finished>[]) {
    vi.useFakeTimers();
    try {
      getNotifications.mockResolvedValue({ items: [], unread_count: 0 });
      const view = render(
        <>
          <NotificationBell />
          {page}
        </>,
      );
      await act(() => vi.advanceTimersByTimeAsync(0));
      getNotifications.mockResolvedValue({ items, unread_count: items.length });
      await act(() => vi.advanceTimersByTimeAsync(30_000));
      return view;
    } finally {
      vi.useRealTimers();
    }
  }

  beforeEach(() => {
    vi.clearAllMocks();
    useAuthMock.mockReturnValue({ isAuthenticated: true, user: { id: "usr_1" }, isLoading: false });
  });

  it("shows when the run is not on screen", async () => {
    await arrive(<ResultOf executionId="exe_other" />, finished("exe_done"));

    expect(toast.success).toHaveBeenCalledTimes(1);
  });

  // It landed on the button that closes the results of that same run.
  it("does not show when the run is on screen, and the bell still counts it", async () => {
    await arrive(<ResultOf executionId="exe_done" />, finished("exe_done"));

    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.getByText("1")).toBeInTheDocument();
  });

  it("shows the other run when two finish and one of them is on screen", async () => {
    await arrive(
      <ResultOf executionId="exe_done" />,
      finished("exe_done"),
      { ...finished("exe_other"), message: "the other one" },
    );

    expect(toast.success).toHaveBeenCalledTimes(1);
    expect(vi.mocked(toast.success).mock.calls[0][1]).toMatchObject({
      description: "the other one",
    });
  });

  it("shows again once the reader has left the run", async () => {
    const { unmount } = await arrive(<ResultOf executionId="exe_done" />);
    unmount();

    await arrive(null, finished("exe_done"));

    expect(toast.success).toHaveBeenCalledTimes(1);
  });
});
