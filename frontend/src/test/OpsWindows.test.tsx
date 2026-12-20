import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn, signOut } from "@/shared/lib/auth";
import { db } from "@/shared/api/mock";
import { choose } from "@/test/choose";
vi.mock("@/shared/ui/charts", () => ({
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
const params = () => new URLSearchParams(window.location.search);
async function open(address: string) {
  window.history.replaceState(null, "", address);
  await signIn("mock@example.com");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
/** «Импорт выписки» of the page heading, next to «Добавить операцию». */
const importButton = () =>
  screen
    .getAllByRole("button", { name: "Импорт выписки" })
    .find((b) => b.closest(".nav-page-actions"))!;

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
});

/** The «Категории» window of «Операции». */
async function openCategories() {
  fireEvent.click(await screen.findByRole("button", { name: /^Категории/ }));
  return screen.findByRole("region", { name: "Категории и правила" });
}

describe("operations: the month, the categories window and the import window (mobile first)", () => {
  it("«Импорт выписки» stands next to «Добавить операцию» and opens the import window", async () => {
    await open("/navigator?tab=transactions&mode=live");
    const add = screen.getByRole("button", { name: "Добавить операцию" });
    expect(importButton().parentElement).toBe(add.parentElement);
    fireEvent.click(importButton());
    const dialog = await screen.findByRole("dialog", { name: "Импорт выписки" });
    expect(within(dialog).getAllByText(/PDF/).length).toBeGreaterThan(0);
  });

  it("from another screen the import opens over the operations and closing it returns there", async () => {
    await open("/navigator?tab=home&mode=live");
    fireEvent.click(importButton());
    const dialog = await screen.findByRole("dialog", { name: "Импорт выписки" });
    expect(params().get("tab")).toBe("transactions");
    expect(params().get("back")).toContain("tab=home");
    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(params().get("tab")).toBe("home"));
  });

  it("the categories window has three tabs: check, rules, the categories themselves", async () => {
    await open("/navigator?tab=transactions&mode=live");
    const dialog = await openCategories();
    expect(params().get("view")).toBe("categories");
    expect(screen.getByRole("dialog", { name: "Категории" })).toBeInTheDocument();
    const tabs = within(dialog).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent?.replace(/\d+$/, ""))).toEqual([
      "Проверьте категорию",
      "Правила категорий",
      "Категории",
    ]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.click(tabs[2]);
    expect(await within(dialog).findByLabelText("Название новой категории")).toBeInTheDocument();
    expect(tabs[2]).toHaveAttribute("aria-selected", "true");
  });

  it.each([
    ["rules", /Правила категорий/],
    ["review", /Проверьте категорию/],
    ["categories", /^Категории$/],
  ])("the old address ?focus=%s opens the categories on its tab", async (focus, tab) => {
    await open(`/navigator?tab=transactions&focus=${focus}&mode=live`);
    const section = await screen.findByRole("region", { name: "Категории и правила" });
    expect(within(section).getByRole("tab", { name: tab })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(params().get("view")).toBe("categories");
    expect(screen.getByRole("dialog", { name: "Категории" })).toBeInTheDocument();
  });

  it("the month stands above the block, outside the filters, and narrows the categories too", async () => {
    await open("/navigator?tab=transactions&mode=live");
    const month = screen.getByRole("group", { name: "Выбор месяца" });
    expect(month.closest(".nav-filters")).toBeNull();
    const before = params().get("month");
    expect(within(month).getByRole("button", { name: "Следующий месяц" })).toBeDisabled();
    fireEvent.click(within(month).getByRole("button", { name: "Предыдущий месяц" }));
    const chosen = params().get("month")!;
    expect(chosen).toMatch(/^\d{4}-\d{2}$/);
    expect(chosen).not.toBe(before);
    // the arrows only change the month, they do not open the history
    expect(screen.queryByRole("dialog")).toBeNull();
    await openCategories();
    expect(params().get("month")).toBe(chosen);
    const window_ = screen.getByRole("dialog", { name: "Категории" });
    fireEvent.click(within(window_).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(params().get("view")).toBeNull());
    expect(params().get("month")).toBe(chosen);
    // no tabs of the page: the categories are a button left of the history
    expect(screen.queryByRole("tablist", { name: "Разделы операций" })).toBeNull();
    fireEvent.click(within(month).getByRole("button", { name: "Следующий месяц" }));
    expect(params().get("month")).toBeNull(); // the current month is the default
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    const history = await screen.findByRole("dialog");
    expect(within(history).queryByRole("combobox", { name: "Месяц" })).toBeNull();
  });

  it("uploaded statements are a tab of the operations history", async () => {
    await open("/navigator?tab=transactions&mode=live");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("tab", { name: "Загруженные выписки" }));
    expect(await within(dialog).findByText(/Вы ещё не загружали выписки/)).toBeInTheDocument();
    expect(
      within(dialog).getByRole("heading", { name: "Загруженные выписки" }),
    ).toBeInTheDocument();
  });

  it("?focus=imports opens the history on the uploaded statements", async () => {
    await open("/navigator?tab=transactions&focus=imports&mode=live");
    const dialog = await screen.findByRole("dialog", { name: "Загруженные выписки" });
    expect(within(dialog).getByRole("tab", { name: "Загруженные выписки" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("operations to check are folded by payment name, the most frequent first, and open on a click", async () => {
    await open("/navigator?tab=transactions&view=categories&month=all&mode=live");
    const dialog = await screen.findByRole("region", { name: "Категории и правила" });
    await within(dialog).findByRole("button", { name: "По названию", pressed: true });
    const groups = [...dialog.querySelectorAll<HTMLDetailsElement>(".nv-review-group")];
    const waiting = db.transactions.filter((x) => x.needsReview && !x.voided);
    const counts = groups.map((g) =>
      Number(g.querySelector("summary")!.textContent!.match(/· (\d+)/)![1]),
    );
    expect(counts).toEqual([...counts].sort((a, b) => b - a));
    expect(counts.reduce((a, b) => a + b, 0)).toBe(waiting.length);
    if (!groups[0].open) {
      groups[0].open = true;
      fireEvent(groups[0], new Event("toggle"));
    }
    await waitFor(() =>
      expect(groups[0].querySelectorAll(".nav-live-row")).toHaveLength(Math.min(20, counts[0])),
    );
  });

  it("each category change gets its own «применить ко всем» with the category's name, all can be applied at once", async () => {
    const merchants = [
      ...new Set(db.transactions.filter((x) => x.needsReview && !x.voided).map((x) => x.merchant)),
    ].slice(0, 2);
    expect(merchants).toHaveLength(2);
    await open("/navigator?tab=transactions&view=categories&month=all&mode=live");
    const dialog = await screen.findByRole("region", { name: "Категории и правила" });
    fireEvent.click(await within(dialog).findByRole("button", { name: "По дате" }));
    const pick = async (merchant: string, category: string) => {
      const select = (await within(dialog).findAllByLabelText(`Категория: ${merchant}`))[0];
      choose(select, category);
      await within(dialog).findByRole("button", {
        name: new RegExp(`ко всем операциям «${merchant}»`),
      });
    };
    await pick(merchants[0], "food");
    await pick(merchants[1], "transport");
    const stack = dialog.querySelector(".nv-toast-stack") as HTMLElement;
    // both toasts stay, each names its category
    expect(within(stack).getAllByRole("status")).toHaveLength(2);
    expect(stack).toHaveTextContent("Продукты");
    expect(stack).toHaveTextContent("Транспорт");
    fireEvent.click(within(stack).getByRole("button", { name: "Применить все" }));
    await waitFor(() => expect(dialog.querySelector(".nv-toast-stack")).toBeNull());
    expect(
      db.transactions
        .filter((x) => x.merchant === merchants[0])
        .every((x) => x.categoryId === "food"),
    ).toBe(true);
    expect(
      db.transactions
        .filter((x) => x.merchant === merchants[1])
        .every((x) => x.categoryId === "transport"),
    ).toBe(true);
  });
});

describe("operations: the filter by category and subcategory", () => {
  it("keeps the choice in the address and offers subcategories of the chosen category", async () => {
    await open("/navigator?tab=transactions&mode=live&month=all&category=cafe");
    const history = await screen.findByRole("dialog", { name: /История операций/ });
    const category = within(history).getByRole("combobox", { name: "Категория" });
    const sub = await within(history).findByRole("combobox", { name: "Подкатегория" });
    choose(sub, "cafe.coffee");
    expect(params().get("subcategory")).toBe("cafe.coffee");
    choose(category, "");
    expect(params().get("category")).toBeNull();
    expect(params().get("subcategory")).toBeNull();
    expect(within(history).queryByRole("combobox", { name: "Подкатегория" })).toBeNull();
  });
});
