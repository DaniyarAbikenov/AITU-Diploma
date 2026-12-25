import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider, queryOptions } from "@tanstack/react-query";
import { ResearchSharePanel } from "@/features/profile/ResearchSharePanel";

const state = vi.hoisted(() => ({
  status: { on: false, available: true, months: 0, consentAt: null, lastAt: null } as Record<
    string,
    unknown
  >,
  agree: vi.fn(),
}));
const row = {
  month: "2026-11",
  incomeBand: "300–500",
  spendPct: 70,
  shares: { food: 30, housing: 25 },
  err30: -0.06,
  err60: null,
  err90: null,
  banks: 2,
  historyMonths: 6,
};

vi.mock("@/shared/lib/auth", () => ({ useSession: () => ({ user: { id: "u1" }, back: false }) }));
vi.mock("@/shared/api/client", () => ({
  api: {
    researchAgree: () => state.agree(),
    researchWithdraw: vi.fn(),
    researchRows: async () => ({ rows: [row] }),
  },
  q: {
    researchStatus: queryOptions({
      queryKey: ["research", "status"],
      queryFn: async () => state.status,
    }),
    researchPreview: queryOptions({
      queryKey: ["research", "preview"],
      queryFn: async () => ({ row }),
    }),
    researchRows: queryOptions({
      queryKey: ["research", "rows"],
      queryFn: async () => ({ rows: [row] }),
    }),
  },
}));

function show(invite: boolean) {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ResearchSharePanel invite={invite} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  cleanup();
  localStorage.clear();
  state.status = { on: false, available: true, months: 0, consentAt: null, lastAt: null };
  state.agree.mockReset();
});

describe("sharing numbers for the forecast model", () => {
  it("shows nothing when sharing is not available for the account", async () => {
    state.status.available = false;
    show(true);
    await new Promise((r) => setTimeout(r, 20));
    expect(document.body.textContent).toBe("");
  });

  it("asks once with two equal buttons, and a refusal is remembered", async () => {
    show(true);
    await screen.findByText("Хотите помочь улучшить прогноз для всех?");
    expect(screen.getByText("Посмотреть, что передаётся")).toBeTruthy();
    fireEvent.click(screen.getByText("Нет, спасибо"));
    expect(document.body.textContent).toBe("");
    expect(localStorage.getItem("fln-research-asked.u1")).toBe("1");
    cleanup();
    show(true);
    await new Promise((r) => setTimeout(r, 20));
    expect(document.body.textContent).toBe("");
  });

  it("shows the persons own row and what never leaves before anything is agreed to", async () => {
    show(true);
    fireEvent.click(await screen.findByText("Посмотреть, что передаётся"));
    await screen.findByText("300–500 тыс. ₸");
    expect(screen.getByText("около 70 %")).toBeTruthy();
    expect(screen.getByText("еда 30, жильё 25")).toBeTruthy();
    expect(screen.getByText("файл выписки и операции")).toBeTruthy();
    expect(state.agree).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Согласен, передавать"));
    await vi.waitFor(() => expect(state.agree).toHaveBeenCalledTimes(1));
  });

  it("with consent given, offers to show, download and withdraw", async () => {
    state.status = {
      on: true,
      available: true,
      months: 3,
      consentAt: "2026-12-25T10:00:00Z",
      lastAt: null,
    };
    show(false);
    await screen.findByText("Показать всё, что передано");
    expect(screen.getByText("Скачать это файлом")).toBeTruthy();
    expect(screen.getByText("Отозвать и удалить переданное")).toBeTruthy();
  });
});
