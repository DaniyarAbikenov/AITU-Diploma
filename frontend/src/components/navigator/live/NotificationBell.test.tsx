import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Notifications } from "@/api/types";
import { NotificationBell } from "./NotificationBell";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const data: Notifications = {
  unread: 2,
  items: [
    {
      id: "late:ob7:2026-12",
      kind: "payment_late",
      level: "warn",
      date: "2026-12-09",
      target: "payments#obligation-7",
      read: false,
      facts: { name: "Кредит", amount: 52000, days: -3 },
    },
    {
      id: "review:90",
      kind: "review",
      level: "info",
      date: "2026-12-12",
      target: "transactions?review=1#review",
      read: false,
      facts: { count: 4 },
    },
    {
      id: "import:3",
      kind: "import",
      level: "info",
      date: "2026-12-11",
      target: "transactions#imports",
      read: true,
      facts: { bank: "Kaspi Bank", account: "Kaspi Gold", parsed: 119 },
    },
  ],
};

const show = (list: Notifications = data) => {
  const qc = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  qc.setQueryData(["notifications"], list);
  const go = vi.fn();
  render(
    <QueryClientProvider client={qc}>
      <NotificationBell go={go} />
    </QueryClientProvider>,
  );
  return { go, qc };
};

describe("NotificationBell", () => {
  it("shows the unread count and lists the notifications", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Уведомления, непрочитанных: 2" }));
    expect(screen.getByText("Не нашли оплату «Кредит»")).toBeInTheDocument();
    expect(screen.getByText("4 операции ждут категорию")).toBeInTheDocument();
    expect(screen.getByText("Загружена выписка Kaspi Bank")).toBeInTheDocument();
    expect(screen.getAllByText("новое")).toHaveLength(2);
  });

  it("opens the screen of a notification and marks it read", async () => {
    const read = vi.spyOn(api, "readNotifications").mockResolvedValue({ ...data, unread: 1 });
    const { go } = show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Проверить" }));
    expect(go).toHaveBeenCalledWith("transactions", { review: "1", focus: "review" });
    await waitFor(() => expect(read).toHaveBeenCalledWith(["review:90"]));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Уведомления, непрочитанных: 1", hidden: true }),
      ).toBeInTheDocument(),
    );
  });

  it("marks everything read at once", async () => {
    const read = vi.spyOn(api, "readNotifications").mockResolvedValue({
      unread: 0,
      items: data.items.map((i) => ({ ...i, read: true })),
    });
    show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Прочитать все" }));
    await waitFor(() => expect(read).toHaveBeenCalledWith(undefined));
    await waitFor(() => expect(screen.queryByText("новое")).not.toBeInTheDocument());
    // the dialog hides the page from assistive tech while it is open
    expect(screen.getByRole("button", { name: "Уведомления", hidden: true })).toBeInTheDocument();
  });

  it("says when there is nothing", () => {
    show({ items: [], unread: 0 });
    fireEvent.click(screen.getByRole("button", { name: "Уведомления" }));
    expect(screen.getByText(/Пока ничего нового/)).toBeInTheDocument();
  });
});
