import { describe, expect, it } from "vitest";
import type { AppNotification } from "@/shared/api/types";
import { badgeText, notificationWords } from "./notifications";

const n = (
  kind: AppNotification["kind"],
  facts: Record<string, unknown>,
  date = "2026-12-14",
): AppNotification => ({
  id: "x",
  kind,
  level: "info",
  date,
  target: "payments",
  read: false,
  facts,
});

describe("notification words", () => {
  it("tells the radar's gap with the server's sentence", () => {
    const msg =
      "16 января не хватит около 40 000 ₸: в этот день Страховка 55 000 ₸, а зарплата придёт 19-го";
    const w = notificationWords(n("gap_ahead", { message: msg, level: "medium" }));
    expect(w).toEqual({
      title: "Скоро может не хватить денег",
      text: msg + ".",
      action: "Открыть план",
    });
    expect(notificationWords(n("gap_ahead", { message: msg, level: "deep" })).title).toBe(
      "Впереди серьёзная нехватка денег",
    );
  });

  it("tells a limit near and over", () => {
    const f = { name: "Еда", spent: 42000, limit: 50000 };
    const near = notificationWords(n("budget", { ...f, over: false }));
    expect(near.title).toBe("Лимит «Еда» почти исчерпан");
    expect(near.text).toContain("при лимите");
    expect(notificationWords(n("budget", { ...f, over: true })).title).toBe("Лимит «Еда» превышен");
  });

  it("tells an unusual expense with the habit", () => {
    const w = notificationWords(
      n("unusual", { merchant: "Нобу", category: "Кафе", amount: 60000, typical: 11000 }),
    );
    expect(w.title).toBe("Необычная трата: Нобу");
    expect(w.text).toContain("«Кафе»");
    expect(w.action).toBe("Открыть операции");
  });

  it("names a payment by how soon it is due", () => {
    const base = { name: "Аренда", amount: 150000 };
    expect(notificationWords(n("payment_due", { ...base, days: 0 })).title).toBe(
      "Сегодня платёж «Аренда»",
    );
    expect(notificationWords(n("payment_due", { ...base, days: 1 })).title).toBe(
      "Завтра платёж «Аренда»",
    );
    expect(notificationWords(n("payment_due", { ...base, days: 2 })).title).toBe(
      "Через 2 дня платёж «Аренда»",
    );
    expect(notificationWords(n("planned_due", { ...base, days: 3 })).title).toBe(
      "Через 3 дня платёж «Аренда»",
    );
    const w = notificationWords(n("payment_due", { ...base, days: 2 }));
    expect(w.text).toBe("150 000 ₸ к оплате, 14 декабря.");
    expect(w.action).toBe("Открыть платёж");
  });

  it("asks to mark a late payment paid", () => {
    const w = notificationWords(
      n("payment_late", { name: "Кредит", amount: 52000, days: -3 }, "2026-12-09"),
    );
    expect(w.title).toBe("Не нашли оплату «Кредит»");
    expect(w.text).toMatch(/^52 000 ₸ нужно было заплатить 9 декабря\. Если уже оплатили/);
  });

  it("counts operations waiting for a category with the right word", () => {
    expect(notificationWords(n("review", { count: 1 })).title).toBe("1 операция ждёт категорию");
    expect(notificationWords(n("review", { count: 3 })).title).toBe("3 операции ждут категорию");
    expect(notificationWords(n("review", { count: 12 })).title).toBe("12 операций ждут категорию");
  });

  it("sums up a loaded statement and only names what happened", () => {
    const clean = notificationWords(
      n("import", {
        bank: "Kaspi Bank",
        account: "Kaspi Gold",
        parsed: 119,
        review: 0,
        skipped: 0,
        duplicates: 0,
      }),
    );
    expect(clean.title).toBe("Загружена выписка Kaspi Bank");
    expect(clean.text).toBe("Счёт «Kaspi Gold», операций: 119.");
    const messy = notificationWords(
      n("import", {
        bank: "Halyk",
        account: null,
        parsed: 40,
        review: 5,
        skipped: 2,
        duplicates: 7,
      }),
    );
    expect(messy.text).toBe(
      "Операций: 40, на проверку: 5, пропущено строк: 2, уже были загружены: 7.",
    );
    expect(notificationWords(n("import", { bank: "Halyk", failed: true })).title).toBe(
      "Выписка Halyk не загрузилась",
    );
  });

  it("keeps the words of a smart card", () => {
    const w = notificationWords(
      n("insight", {
        title: "Не хватает денег",
        text: "До зарплаты 3 дня",
        actionLabel: "Открыть план",
      }),
    );
    expect(w).toEqual({
      title: "Не хватает денег",
      text: "До зарплаты 3 дня",
      action: "Открыть план",
    });
  });

  it("shows the unread count on the badge", () => {
    expect(badgeText(0)).toBe("");
    expect(badgeText(4)).toBe("4");
    expect(badgeText(12)).toBe("9+");
  });
});
