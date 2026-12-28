// Shared setup of the LiveCrud.*.test.tsx files: the navigator in «Мои данные» on the in-memory mock API.
import { beforeEach, expect, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { accounts } from "@/shared/api/mock";
import { signIn, signOut } from "@/shared/lib/auth";

function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
export async function open(tab?: string) {
  await signIn("mock@example.com");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
  if (tab === "Профиль") {
    openAccountMenu();
    fireEvent.click(screen.getByRole("button", { name: new RegExp(tab) }));
  } else if (tab) fireEvent.click(screen.getAllByRole("button", { name: new RegExp(tab) })[0]);
  // the profile has four sections; the money settings these tests use are in «Финансовые параметры»
  if (tab === "Профиль") fireEvent.click(await screen.findByRole("tab", { name: "Финансы" }));
}
/** The avatar in the top bar opens the menu with the profile, the FAQ and the way out. */
export function openAccountMenu() {
  fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
}
/** «Добавить» in the top bar opens a menu with «Добавить операцию» and «Импорт выписки». */
export async function openAddMenu() {
  await waitFor(() => expect(document.querySelector(".nav-add-button")).not.toBeNull());
  fireEvent.click(document.querySelector(".nav-add-button")!);
}
export async function clickAdd(name: string | RegExp) {
  await openAddMenu();
  fireEvent.click(await screen.findByRole("button", { name }));
}
export const dialog = () => screen.getByRole("dialog");
export const planNav = () => within(screen.getByRole("navigation", { name: "Разделы плана" }));
/** "Plan → Payments and incomes", where the lists are edited. */
export async function openPayments() {
  await open("План");
  fireEvent.click(planNav().getByRole("button", { name: "Платежи и доходы" }));
}

/** Registers the per-test reset; call once at the top of each LiveCrud.*.test.tsx. */
export function resetLiveCrudBeforeEach() {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.stubGlobal("localStorage", storage());
    vi.stubGlobal("sessionStorage", storage());
    vi.stubGlobal("confirm", () => true);
    signOut();
    accounts.forEach((a) =>
      Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
    );
  });
}
