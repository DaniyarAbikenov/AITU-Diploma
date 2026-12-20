// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { MonthStory as Story } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { CARD_MS } from "@/shared/lib/month-story";
import { MonthStory } from "./MonthStory";

// jsdom has no PointerEvent: a mouse event with the same name carries the coordinates
if (typeof window.PointerEvent === "undefined") {
  (window as unknown as { PointerEvent: typeof MouseEvent }).PointerEvent = class extends (
    MouseEvent
  ) {};
}

const story: Story = {
  period: "2026-09",
  eligible: true,
  coverage: 1,
  cards: [
    {
      key: "month",
      title: "Ваш месяц",
      value: 100000,
      unit: "₸",
      text: "Пришло много, ушло меньше.",
      extra: {},
    },
    {
      key: "category",
      title: "Главная категория",
      value: 50000,
      unit: "₸",
      text: "Больше всего на еду.",
      extra: {},
    },
    {
      key: "step",
      title: "Шаг на завтра",
      value: 20000,
      unit: "₸",
      text: "В день зарплаты можно отложить.",
      extra: { action: "reminder" },
    },
  ],
};

const setup = (over: Partial<Parameters<typeof MonthStory>[0]> = {}) => {
  const props = { story, onClose: vi.fn(), onSeen: vi.fn(), onReminder: vi.fn(), ...over };
  render(<MonthStory {...props} />);
  return props;
};
const showing = () => screen.getByRole("dialog").querySelector(".nv-story-head")?.textContent;

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  document.body.style.pointerEvents = "";
});

describe("the month story", () => {
  it("is a dialog with the text in a polite live region", () => {
    setup();
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByRole("dialog").querySelector("[aria-live=polite]")?.textContent).toContain(
      "Ваш месяц",
    );
  });

  it("taps change the card: the left third back, the rest forward; no back on the first, no close on the last", () => {
    const p = setup();
    fireEvent.click(screen.getByRole("button", { name: ru.story.back }));
    expect(showing()).toBe("Ваш месяц");
    fireEvent.click(screen.getByRole("button", { name: ru.story.next }));
    expect(showing()).toBe("Главная категория");
    fireEvent.click(screen.getByRole("button", { name: ru.story.back }));
    expect(showing()).toBe("Ваш месяц");
    fireEvent.click(screen.getByRole("button", { name: ru.story.next }));
    fireEvent.click(screen.getByRole("button", { name: ru.story.next }));
    fireEvent.click(screen.getByRole("button", { name: ru.story.next }));
    expect(showing()).toBe("Шаг на завтра");
    expect(p.onClose).not.toHaveBeenCalled();
  });

  it("the timer moves to the next card after six seconds and never closes the last one", () => {
    const p = setup();
    act(() => void vi.advanceTimersByTime(CARD_MS + 200));
    expect(showing()).toBe("Главная категория");
    act(() => void vi.advanceTimersByTime(CARD_MS * 5));
    expect(showing()).toBe("Шаг на завтра");
    expect(p.onClose).not.toHaveBeenCalled();
  });

  it("a hold stops the timer and a release goes on", () => {
    setup();
    const dialog = screen.getByRole("dialog");
    fireEvent.pointerDown(dialog, { clientY: 300 });
    act(() => void vi.advanceTimersByTime(CARD_MS * 3));
    expect(showing()).toBe("Ваш месяц");
    fireEvent.pointerUp(dialog, { clientY: 300 });
    act(() => void vi.advanceTimersByTime(CARD_MS + 200));
    expect(showing()).toBe("Главная категория");
  });

  it("a hidden tab pauses the timer", () => {
    setup();
    vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    act(() => void vi.advanceTimersByTime(CARD_MS * 3));
    expect(showing()).toBe("Ваш месяц");
  });

  it("with reduced motion the timer never starts", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    setup();
    act(() => void vi.advanceTimersByTime(CARD_MS * 4));
    expect(showing()).toBe("Ваш месяц");
    vi.unstubAllGlobals();
  });

  it("Escape and the cross close; the arrows move", () => {
    const p = setup();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    expect(showing()).toBe("Главная категория");
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowLeft" });
    expect(showing()).toBe("Ваш месяц");
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(p.onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: ru.story.close }));
    expect(p.onClose).toHaveBeenCalledTimes(2);
  });

  it("a swipe down closes", () => {
    const p = setup();
    const dialog = screen.getByRole("dialog");
    fireEvent.pointerDown(dialog, { clientY: 100 });
    fireEvent.pointerUp(dialog, { clientY: 260 });
    expect(p.onClose).toHaveBeenCalled();
  });

  it("closing early is not a full view; the last card is reported once", () => {
    const p = setup();
    fireEvent.click(screen.getByRole("button", { name: ru.story.close }));
    expect(p.onSeen).not.toHaveBeenCalled();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    expect(p.onSeen).toHaveBeenCalledTimes(1);
    expect(p.onSeen).toHaveBeenCalledWith(true);
  });

  it("the last card offers the reminder and «later»", () => {
    const p = setup();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "ArrowRight" });
    fireEvent.click(screen.getByRole("button", { name: ru.story.reminder }));
    expect(p.onReminder).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: ru.story.later }));
    expect(p.onClose).toHaveBeenCalled();
  });
});

describe("the words of the story", () => {
  it("has no blaming or alarming words", () => {
    const words = JSON.stringify(ru.story, (_k, v) => (typeof v === "function" ? v(1, 2) : v));
    expect(words).not.toMatch(/перерасход|превысил|превышен/i);
  });
});
