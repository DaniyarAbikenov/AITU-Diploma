import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Feed, Notifications } from "@/shared/api/types";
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

const show = (list: Notifications = data, feed: Feed = { enabled: true, items: [], unread: 0 }) => {
  const qc = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  qc.setQueryData(["notifications"], list);
  qc.setQueryData(["feed"], feed);
  const go = vi.fn();
  render(
    <QueryClientProvider client={qc}>
      <NotificationBell go={go} />
    </QueryClientProvider>,
  );
  return { go, qc };
};

describe("NotificationBell", () => {
  const thread = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));

  it("shows the unread count and lists the notifications by stream", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Уведомления, непрочитанных: 2" }));
    // the first stream with something unread is open
    expect(screen.getByText("Не нашли оплату «Кредит»")).toBeInTheDocument();
    expect(screen.queryByText("Загружена выписка Kaspi Bank")).not.toBeInTheDocument();
    thread(/^Данные/);
    expect(screen.getByText("4 операции ждут категорию")).toBeInTheDocument();
    expect(screen.getByText("Загружена выписка Kaspi Bank")).toBeInTheDocument();
    thread(/^Накопления/);
    expect(screen.getByText(/Здесь появятся напоминания о крупных платежах/)).toBeInTheDocument();
  });

  it("counts the savings stream and records a contribution", async () => {
    const act = vi
      .spyOn(api, "feedAction")
      .mockResolvedValue({ enabled: true, items: [], unread: 0 });
    show(
      { items: [], unread: 0 },
      {
        enabled: true,
        unread: 1,
        items: [
          {
            id: "7",
            kind: "milestone",
            level: "warn",
            status: "unread",
            createdAt: "2026-12-16",
            facts: {
              plannedId: "3",
              name: "Налог",
              days: 12,
              left: 100000,
              total: 100000,
              step: 100000,
            },
          },
        ],
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Уведомления, непрочитанных: 1" }));
    expect(screen.getByText("До платежа «Налог» 12 дней")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Отложить 100/ }));
    await waitFor(() =>
      expect(act).toHaveBeenCalledWith("7", "saved", { plannedId: 3, amount: 100000 }),
    );
  });

  it("opens the screen of a notification and marks it read", async () => {
    const read = vi.spyOn(api, "readNotifications").mockResolvedValue({ ...data, unread: 1 });
    const { go } = show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    thread(/^Данные/);
    fireEvent.click(screen.getByRole("button", { name: "Проверить" }));
    expect(go).toHaveBeenCalledWith("transactions", { review: "1", focus: "review" });
    await waitFor(() => expect(read).toHaveBeenCalledWith(["review:90"]));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Уведомления, непрочитанных: 1", hidden: true }),
      ).toBeInTheDocument(),
    );
  });

  it("marks one notification read and keeps the rest", async () => {
    const read = vi.spyOn(api, "readNotifications").mockResolvedValue({ ...data, unread: 1 });
    show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Прочитано" }));
    await waitFor(() => expect(read).toHaveBeenCalledWith(["late:ob7:2026-12"]));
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
    expect(screen.getByText(/Платежей на ближайшие дни и предупреждений нет/)).toBeInTheDocument();
  });
});
