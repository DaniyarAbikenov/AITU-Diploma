import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { personalInflation } from "@/shared/api/mock";
import type { PersonalInflation as Data } from "@/shared/api/types";
import { PersonalInflation } from "./PersonalInflation";

// the query keeps a direct reference to the api function, so the answer is put into the cache itself
function show(patch: Partial<Data> = {}, onSort = () => {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["personalInflation"], { ...personalInflation(), ...patch });
  render(
    <QueryClientProvider client={client}>
      <PersonalInflation onSort={onSort} />
    </QueryClientProvider>,
  );
}
const page = () => document.body.textContent ?? "";

afterEach(() => {
  cleanup();
});

describe("«Ваша инфляция»", () => {
  it.each([
    [0.091, 0.087, "По стране: 8,7%. У вас на 0,4 выше."],
    [0.083, 0.087, "По стране: 8,7%. У вас на 0,4 ниже."],
    [0.087, 0.0871, "По стране: 8,7%. У вас так же, как по стране."],
  ])("%s against %s", async (personal, official, line) => {
    show({ personal, official });
    expect(await screen.findByText(line)).toBeInTheDocument();
  });

  it("says what is counted and leads to sorting the rest", async () => {
    const sort = vi.fn();
    show({}, sort);
    expect(await screen.findByText("Ваши цены выросли на 9,1% за год")).toBeInTheDocument();
    expect(screen.getByText("Учтено 72% ваших трат")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Разобрать остальное" }));
    expect(sort).toHaveBeenCalled();
    const rows = screen.getAllByRole("listitem");
    expect(rows).toHaveLength(6); // five biggest and the rest as one line
    expect(rows[0]).toHaveTextContent("Продукты · 40% трат · цены +10,2% · даёт 4,1 из 9,1");
    expect(rows[5]).toHaveTextContent("Остальное");
    expect(page()).not.toMatch(/п\.п\.|модел|stat\.gov/);
  });

  it("explains the count on the person's first category", async () => {
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Как это считается?" }));
    const dialog = await screen.findByRole("dialog", { name: "Как это считается?" });
    expect(within(dialog).getByText("Продукты: 40% трат × 10,2% = 4,1")).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Итого: 9,1%");
    expect(dialog).toHaveTextContent("Цены: stat.gov.kz, раз в месяц. Курс: Нацбанк РК.");
  });

  it("says «примерно» when less than half of the spending is counted", async () => {
    show({ coverage: 0.4 });
    expect(
      await screen.findByText("Ваши цены выросли примерно на 9,1% за год"),
    ).toBeInTheDocument();
  });

  it("shows no number without spending", async () => {
    show({ personal: null, coverage: 0, uncategorizedMinor: 0, contributions: [] });
    expect(
      await screen.findByText("Пока не из чего считать. Загрузите выписку."),
    ).toBeInTheDocument();
    expect(page()).not.toContain("%");
  });
});
