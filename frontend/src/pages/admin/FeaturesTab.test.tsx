import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { adminApi, type AdminFeature } from "@/shared/api/admin";
import { FeaturesTab } from "./FeaturesTab";

const feature = (p: Partial<AdminFeature>): AdminFeature => ({
  key: "assistant",
  group: "functions",
  groupTitle: "Функции",
  title: "Ассистент",
  about: "",
  risky: false,
  hasAudience: true,
  hasText: false,
  choices: [],
  state: { on: true, audience: "all", users: [], choice: null, text: "" },
  isDefault: true,
  version: 0,
  updatedAt: null,
  updatedBy: null,
  ...p,
});
const overview = feature({
  key: "overview",
  group: "overview",
  groupTitle: "Экран «Обзор»",
  title: "Как показывать «Обзор»",
  hasAudience: false,
  choices: [
    { id: "smart", title: "Умный" },
    { id: "static", title: "Статичный" },
  ],
  state: { on: true, audience: "all", users: [], choice: "smart", text: "" },
});
const goals = feature({ key: "section.goals", title: "Цели", risky: true, version: 3 });

async function show() {
  vi.spyOn(adminApi, "features").mockResolvedValue([feature({}), overview, goals]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FeaturesTab />
    </QueryClientProvider>,
  );
  await screen.findByText("Ассистент");
}
beforeEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("admin: functions", () => {
  it("turns a function off without a password", async () => {
    const put = vi.spyOn(adminApi, "setFeature").mockResolvedValue([]);
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Выключить: Ассистент" }));
    const box = within(screen.getByRole("dialog"));
    expect(box.queryByLabelText(/Ваш пароль/)).toBeNull();
    fireEvent.click(box.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(put).toHaveBeenCalledTimes(1));
    expect(put.mock.calls[0]).toEqual([
      "assistant",
      { on: false, audience: "all", users: [], choice: null, text: "", version: 0 },
    ]);
  });
  it("switches the overview to the static one", async () => {
    const put = vi.spyOn(adminApi, "setFeature").mockResolvedValue([]);
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Настроить: Как показывать «Обзор»" }));
    fireEvent.click(screen.getByLabelText("Статичный"));
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(put.mock.calls[0]?.[1].choice).toBe("static"));
  });
  it("asks the password for a section and shows the refusal of the server", async () => {
    const put = vi
      .spyOn(adminApi, "setFeature")
      .mockRejectedValue(new Error("Хотя бы один раздел должен быть открыт всем"));
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Выключить: Цели" }));
    fireEvent.change(screen.getByLabelText(/Ваш пароль/), { target: { value: "synthetic" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    expect(await screen.findByText(/Хотя бы один раздел/)).toBeInTheDocument();
    expect(put.mock.calls[0][1]).toMatchObject({ on: false, version: 3, password: "synthetic" });
  });
  it("returns an earlier version", async () => {
    vi.spyOn(adminApi, "featureVersions").mockResolvedValue([
      {
        version: 3,
        words: "включено",
        text: "",
        changedAt: "2026-12-19T10:00:00",
        changedBy: null,
        note: null,
      },
      {
        version: 2,
        words: "выключено",
        text: "",
        changedAt: "2026-12-18T10:00:00",
        changedBy: "a@example.com",
        note: null,
      },
    ]);
    const back = vi.spyOn(adminApi, "rollbackFeature").mockResolvedValue([]);
    await show();
    fireEvent.click(screen.getByRole("button", { name: "История: Цели" }));
    const button = await screen.findByRole("button", { name: "Вернуть" });
    expect(button).toBeDisabled(); // a risky one waits for the password
    fireEvent.change(screen.getByLabelText(/Ваш пароль/), { target: { value: "synthetic" } });
    fireEvent.click(button);
    await waitFor(() =>
      expect(back).toHaveBeenCalledWith("section.goals", {
        to: 2,
        version: 3,
        password: "synthetic",
      }),
    );
  });
});
