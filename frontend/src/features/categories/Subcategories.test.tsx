import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import type { SubCard } from "@/shared/api/types";
import { BreakdownBar, SurveyCards } from "./Subcategories";

const chip = (id: string, label: string, typical: number) => ({
  id,
  label,
  emoji: "•",
  custom: false,
  level: 0,
  ticket: null,
  typical,
  hint: null,
});
const card: SubCard = {
  category: "cafe",
  name: "Кафе",
  monthly: 18400,
  firstChips: 6,
  chips: [chip("cafe.coffee", "Кофе", 1500), chip("cafe.fastfood", "Фастфуд", 2800)],
  places: [{ merchant: "Cofix", ops: 3, amount: 4500 }],
};

const show = (onDone = () => {}) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <div role="dialog">
        <SurveyCards card={card} onDone={onDone} notify={() => {}} />
      </div>
    </QueryClientProvider>,
  );
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

afterEach(() => vi.restoreAllMocks());

describe("survey about a category", () => {
  it("walks chips, sums and places and sends the answers", async () => {
    const answer = vi.spyOn(api, "subAnswer").mockResolvedValue({ ok: true });
    const bind = vi.spyOn(api, "bindPlace").mockResolvedValue({ ok: true });
    const done = vi.fn();
    show(done);
    press("Кофе");
    press("Кофе"); // the second tap is the star
    expect(screen.getByRole("button", { name: "Кофе, больше всего" })).toBeTruthy();
    press("Готово");
    expect(screen.getByRole("heading", { name: "Сколько обычно за раз?" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^1[\s  ]?500/ }));
    press("Готово");
    const place = screen.getByRole("group", { name: "Cofix" });
    fireEvent.click(within(place).getByRole("button", { name: "• Кофе" }));
    press("Готово");
    await vi.waitFor(() => expect(done).toHaveBeenCalled());
    expect(answer).toHaveBeenCalledWith("cafe", [{ subId: "cafe.coffee", level: 2, ticket: 1500 }]);
    expect(bind).toHaveBeenCalledWith("Cofix", "cafe.coffee");
  });

  it("can be skipped without an answer", async () => {
    const skip = vi.spyOn(api, "subSkip").mockResolvedValue({ ok: true });
    const answer = vi.spyOn(api, "subAnswer");
    const done = vi.fn();
    show(done);
    press("Пропустить");
    await vi.waitFor(() => expect(done).toHaveBeenCalled());
    expect(skip).toHaveBeenCalledWith("cafe");
    expect(answer).not.toHaveBeenCalled();
  });

  it("draws a fact and an estimate differently", () => {
    const { container } = render(
      <>
        <BreakdownBar line={{ share: 0.62, source: "data" }} />
        <BreakdownBar line={{ share: 0.2, source: "answers" }} />
      </>,
    );
    const fills = container.querySelectorAll(".nv-sub-fill");
    expect(fills[0].className).toContain("data");
    expect(fills[1].className).toContain("answers");
  });
});
