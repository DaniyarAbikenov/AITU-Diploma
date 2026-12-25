import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { MoneyInput } from "@/shared/ui/money-input";

import { verdictLines } from "./words";

const t = ru.spendCheck;

/** «Могу ли я потратить»: an amount, the answer at once, nothing is saved or changed. */
export function SpendCheck() {
  const [raw, setRaw] = useState("");
  const check = useMutation({ mutationFn: (amount: number) => api.spendCheck(amount) });
  const amount = Number(raw);
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (amount > 0) check.mutate(amount);
  };
  const c = check.data;
  return (
    <section className="nv-block" aria-label={t.title}>
      <h2>{t.title}</h2>
      <form className="nv-chat-form" onSubmit={send}>
        <MoneyInput
          value={raw}
          min={1}
          max={1e9}
          inputMode="decimal"
          placeholder={t.placeholder}
          aria-label={t.placeholder}
          onValueChange={(v) => {
            setRaw(v);
            check.reset();
          }}
        />
        <button type="submit" className="nav-primary" disabled={check.isPending || !(amount > 0)}>
          {t.check}
        </button>
      </form>
      {check.isError && (
        <p className="nav-error" role="alert">
          {t.error}
        </p>
      )}
      {c && (
        <div role="status" className={c.verdict === "yes" ? "nv-spend-yes" : "nv-spend-no"}>
          <p>
            <strong>{c.verdict === "yes" ? t.yes : t.no}</strong>
          </p>
          {verdictLines(c).map((line) => (
            <p key={line} className="nav-small">
              {line}
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
