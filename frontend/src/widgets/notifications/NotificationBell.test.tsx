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

  it("shows «read» before the server answers", async () => {
    let answer: (v: Notifications) => void = () => {};
    const read = vi
      .spyOn(api, "readNotifications")
      .mockReturnValue(new Promise<Notifications>((r) => (answer = r)));
    show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Прочитано" }));
    // the request is still open, the screen has already changed
    expect(read).toHaveBeenCalledWith(["late:ob7:2026-12"]);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Уведомления, непрочитанных: 1", hidden: true }),
      ).toBeInTheDocument(),
    );
    answer({ ...data, unread: 1 });
  });

  it("puts the notification back when the server refuses", async () => {
    vi.spyOn(api, "readNotifications").mockRejectedValue(new Error("down"));
    show();
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Прочитано" }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Прочитано" })).toBeInTheDocument(),
    );
    expect(
      screen.getByRole("button", { name: "Уведомления, непрочитанных: 2", hidden: true }),
    ).toBeInTheDocument();
  });

  it("marks a savings message read at once", async () => {
    let answer: (v: Feed) => void = () => {};
    const act = vi.spyOn(api, "feedAction").mockReturnValue(new Promise<Feed>((r) => (answer = r)));
    const msg = (id: string, kind: "missed" | "no_income") => ({
      id,
      kind,
      level: "info" as const,
      status: "unread" as const,
      createdAt: "2026-12-16",
      facts: {},
    });
    show({ items: [], unread: 0 }, { enabled: true, unread: 1, items: [msg("5", "missed")] });
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    fireEvent.click(screen.getByRole("button", { name: "Прочитано" }));
    expect(act).toHaveBeenCalledWith("5", "read");
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Прочитано" })).not.toBeInTheDocument(),
    );
    answer({ enabled: true, unread: 0, items: [] });
  });

  it("says when there is nothing", () => {
    show({ items: [], unread: 0 });
    fireEvent.click(screen.getByRole("button", { name: "Уведомления" }));
    expect(screen.getByText(/Платежей на ближайшие дни и предупреждений нет/)).toBeInTheDocument();
  });

  it("keeps the tips in the savings stream and lets a tired one be put off or hidden", async () => {
    const later = vi.spyOn(api, "snoozeSmart").mockResolvedValue({ ok: true } as never);
    const hide = vi.spyOn(api, "hideSmart").mockResolvedValue({ ok: true } as never);
    const dismiss = vi.spyOn(api, "dismissInsight").mockResolvedValue({ ok: true } as never);
    const tip = (id: string, key: string, title: string, legacy = false) => ({
      id,
      kind: "insight" as const,
      level: "info" as const,
      date: "2026-12-12",
      target: "goals",
      read: true,
      facts: { title, text: "Текст", actionLabel: "Открыть", key, tip: true, legacy },
    });
    show({
      unread: 0,
      items: [
        tip("insight:K101:a", "K101:goal_gap:goal:1", "Сколько осталось до цели"),
        tip("insight:K185:c", "K185:saving:c", "Можно откладывать больше"),
        tip("insight:legacy:pace:b", "pace", "К концу месяца расходы около 400 000", true),
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: /Уведомления/ }));
    thread(/^Накопления/);
    expect(screen.getByText("Сколько осталось до цели")).toBeInTheDocument();
    expect(screen.getByText(/К концу месяца расходы/)).toBeInTheDocument();
    // the older hint cannot be put off, only hidden
    expect(screen.getAllByRole("button", { name: "Напомнить позже" })).toHaveLength(2);
    // each action takes the item off the list at once
    fireEvent.click(screen.getAllByRole("button", { name: "Напомнить позже" })[0]);
    await waitFor(() =>
      expect(screen.queryByText("Сколько осталось до цели")).not.toBeInTheDocument(),
    );
    await waitFor(() => expect(later).toHaveBeenCalledWith("K101:goal_gap:goal:1", 3));
    fireEvent.click(screen.getAllByRole("button", { name: "Скрыть" })[0]);
    await waitFor(() =>
      expect(screen.queryByText("Можно откладывать больше")).not.toBeInTheDocument(),
    );
    await waitFor(() => expect(hide).toHaveBeenCalledWith("K185:saving:c"));
    fireEvent.click(screen.getByRole("button", { name: "Скрыть" }));
    await waitFor(() => expect(dismiss).toHaveBeenCalledWith("pace"));
  });
});
