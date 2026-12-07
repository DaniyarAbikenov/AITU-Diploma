import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
import { accounts, db } from "@/api/mock";
import { signIn, signOut } from "@/lib/auth";

vi.mock("@/components/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
async function open() {
  await signIn("mock@example.com");
  window.history.replaceState(null, "", "/navigator?mode=live&tab=scenarios");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { name: "Сценарии", level: 2 });
  await screen.findByText(/Показано/);
  // the profile tags (job, car, ...) come from other queries: wait for them, or the filter is not applied yet
  await screen.findByRole("heading", { name: /Повышение заработной платы/ });
}
const titles = () => screen.queryAllByRole("heading", { level: 3 }).map((h) => h.textContent ?? "");

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
  db.me.essentialExpenses = 100_000;
  accounts.forEach((a) =>
    Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
  );
});

describe("Сценарии", () => {
  it("hides scenarios the profile cannot use and shows them when the filter is off", async () => {
    await open();
    expect(titles().some((x) => x.includes("Подработка в такси"))).toBe(false); // no car in the profile
    expect(titles().some((x) => x.includes("Повышение заработной платы"))).toBe(true); // there is a job
    fireEvent.click(screen.getByLabelText("Подходят моему профилю"));
    expect(titles().some((x) => x.includes("Подработка в такси"))).toBe(true);
    expect(screen.getByText(/Нужно: Автомобиль/)).toBeInTheDocument();
  });

  it("a hand-ticked tag in the profile reveals its scenarios and is remembered", async () => {
    await open();
    fireEvent.click(screen.getByText(/Мой профиль для подбора/));
    fireEvent.click(screen.getByLabelText("Автомобиль", { exact: false }));
    expect(titles().some((x) => x.includes("Подработка в такси"))).toBe(true);
    expect(localStorage.getItem("navigator.scenarioTags")).toContain("car");
  });

  it("searches and filters by type and category", async () => {
    await open();
    fireEvent.click(screen.getByLabelText("Подходят моему профилю"));
    fireEvent.change(screen.getByLabelText("Найти сценарий"), { target: { value: "инфляц" } });
    expect(titles()).toHaveLength(1);
    fireEvent.change(screen.getByLabelText("Найти сценарий"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Шок" }));
    expect(titles()).toHaveLength(1);
    expect(titles()[0]).toContain("Увольнение");
    fireEvent.click(screen.getByRole("button", { name: "Все типы" }));
    fireEvent.change(screen.getByLabelText("Категория"), { target: { value: "5" } });
    expect(titles()).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Сбросить фильтры" }));
    expect(screen.getByLabelText("Подходят моему профилю")).toBeChecked();
  });

  it("shows the specialist and investment lines and the expert-estimate note on an opened card", async () => {
    await open();
    fireEvent.click(screen.getByLabelText("Подходят моему профилю"));
    expect(
      screen.getByText(/Распространённость — экспертная оценка, не вероятность/),
    ).toBeInTheDocument();
    const law = screen.getByRole("heading", { name: /Юридические консультации/ }).closest("li")!;
    fireEvent.click(within(law).getByRole("button", { name: "Подробнее" }));
    expect(
      within(law).getByText("Проверьте с юристом / налоговым консультантом, это не совет"),
    ).toBeInTheDocument();
    expect(within(law).getByText(/Распространённость: распространённый/)).toBeInTheDocument();
    const shares = screen.getByRole("heading", { name: /Покупка акций/ }).closest("li")!;
    fireEvent.click(within(shares).getByRole("button", { name: "Подробнее" }));
    expect(
      within(shares).getByText(/моделирование последствий, а не рекомендация/),
    ).toBeInTheDocument();
    expect(
      within(shares).getByText("Проверьте с финансовым консультантом, это не совет"),
    ).toBeInTheDocument();
    expect(
      within(shares).getAllByText(/Расчёта для этого сценария пока нет/).length,
    ).toBeGreaterThan(0);
  });

  it("calculates from the typed numbers and reports a missing one", async () => {
    await open();
    const row = screen.getByRole("heading", { name: /Увольнение/ }).closest("li")!;
    fireEvent.click(within(row).getByRole("button", { name: "Подробнее" }));
    const months = await within(row).findByLabelText(/Сколько месяцев без работы/);
    fireEvent.click(within(row).getByRole("button", { name: "Рассчитать" }));
    expect(await within(row).findByRole("alert")).toHaveTextContent("Заполните поле");
    fireEvent.change(months, { target: { value: "4" } });
    fireEvent.click(within(row).getByRole("button", { name: "Рассчитать" }));
    await waitFor(() => expect(within(row).getByText(/{"months":4}/)).toBeInTheDocument());
    expect(within(row).getByText(/Что не учитывается/)).toBeInTheDocument();
    expect(within(row).getByText(/не прогноз события и не совет/)).toBeInTheDocument();
  });

  it("lists overlapping scenarios by name with a warning not to add them up", async () => {
    await open();
    const row = screen.getByRole("heading", { name: /Повышение заработной платы/ }).closest("li")!;
    fireEvent.click(within(row).getByRole("button", { name: "Подробнее" }));
    expect(within(row).getByText(/Пересекается с: Повышение в должности/)).toBeInTheDocument();
    expect(within(row).getByText(/нельзя просто складывать/)).toBeInTheDocument();
  });
});
