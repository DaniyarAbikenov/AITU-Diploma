import { useState, type ReactNode } from "react";
import { MoneyInput } from "@/shared/ui/money-input";
import { NumberInput } from "@/shared/ui/number-input";
import { formatAmount } from "@/shared/lib/money-input";
import { safeDailyFromDays } from "@/shared/lib/safe-to-spend";
import { ru } from "@/shared/i18n/ru";
import "./daily-calculator.css";

/** The example of the headline: 41 000 on the card, nine days to go. The link preview shows the same 2 466 ₸. */
const EXAMPLE = { card: "41000", payments: "18800", days: "9" };
const MAX_DAYS = 62;
const money = (n: number) => `${formatAmount(String(n))} ₸`;

/** The daily amount from three numbers. The dates of the payments are not known here, so all of them are set aside at
 *  once; with dates (after the sign-up) the server calculates it. */
export function dailyAmount(card: number, payments: number, days: number) {
  const due = [payments, ...Array.from({ length: days - 1 }, () => 0)];
  return safeDailyFromDays(card, due);
}

/** Try it without an account: nothing typed here leaves the page. `children` is the next step under the answer. */
export function DailyCalculator({ id, children }: { id: string; children?: ReactNode }) {
  const t = ru.dailyCalculator;
  const [v, setV] = useState(EXAMPLE);
  const [touched, setTouched] = useState(false);
  const set = (part: Partial<typeof EXAMPLE>) => {
    setV((old) => ({ ...old, ...part }));
    setTouched(true);
  };
  const card = Number(v.card || NaN);
  const payments = Number(v.payments || 0);
  const days = Number(v.days || NaN);
  const ready = Number.isFinite(card) && days >= 1 && days <= MAX_DAYS;
  const r = ready ? dailyAmount(card, payments, days) : null;
  const short = !!r && r.deficit > 0;
  return (
    <section className="dcalc" aria-label={t.aria}>
      <div role="status">
        <p className="dcalc-title">{short ? t.short : t.title}</p>
        <p className="dcalc-amount">{r ? money(short ? r.deficit : r.safeDaily) : "—"}</p>
        <p className="dcalc-unit">{!r ? t.fill(MAX_DAYS) : short ? t.shortUnit : t.perDay}</p>
      </div>
      <label className="dcalc-row">
        <span>{t.card}</span>
        <MoneyInput
          id={id}
          min={0}
          max={999_999_999}
          value={v.card}
          onValueChange={(x) => set({ card: x })}
        />
      </label>
      <label className="dcalc-row">
        <span>
          {t.payments}
          <small>{t.paymentsHint}</small>
        </span>
        <MoneyInput
          min={0}
          max={999_999_999}
          value={v.payments}
          onValueChange={(x) => set({ payments: x })}
        />
      </label>
      <label className="dcalc-row">
        <span>{t.days}</span>
        <NumberInput
          min={1}
          max={MAX_DAYS}
          value={v.days}
          onChange={(e) => set({ days: e.target.value })}
        />
      </label>
      <p className="dcalc-note">
        {r && !short && t.formula(money(card), money(payments), money(card - payments), days)}
        {!touched && <> {t.example}</>}
      </p>
      {children}
    </section>
  );
}
