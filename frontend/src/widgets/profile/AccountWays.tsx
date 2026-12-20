import { useFeature } from "@/shared/lib/features";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp, PenLine } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { needsDecision } from "@/shared/lib/regular-topup";
import { ImportPanel } from "@/features/import-statement/ImportPanel";
import { NewAccount } from "./LiveProfile";

const t = ru.accountWays;

type Way = "statement" | "manual" | null;

/** Two cards to choose from: upload a statement or add an account by hand. A card opens only its own context;
 * after every action the pair of cards comes back. */
export function AccountWays({
  today,
  notify,
  balanceRequired = false,
}: {
  today: string;
  notify: (m: string) => void;
  balanceRequired?: boolean;
}) {
  const imports = useFeature("imports");
  const [way, setWay] = useState<Way>(null);
  const back = () => setWay(null);
  if (way === null)
    return (
      <div className="nav-ways" role="group" aria-label={t.group}>
        {imports && (
          <button type="button" className="nav-way-card" onClick={() => setWay("statement")}>
            <FileUp aria-hidden="true" size={22} />
            <strong>{t.statement}</strong>
            <span className="nav-small">{t.statementText}</span>
          </button>
        )}
        <button type="button" className="nav-way-card" onClick={() => setWay("manual")}>
          <PenLine aria-hidden="true" size={22} />
          <strong>{t.manual}</strong>
          <span className="nav-small">{balanceRequired ? t.manualRequiredText : t.manualText}</span>
        </button>
      </div>
    );
  return (
    <section
      className="nav-panel nav-way-context"
      aria-label={way === "statement" ? t.statement : t.manual}
    >
      <h2>{way === "statement" ? t.statement : t.manual}</h2>
      {way === "statement" ? (
        <>
          <ImportPanel
            onDone={(r) => {
              notify(t.imported(r.parsed));
              if (!needsDecision(r)) back(); // a goal and a monthly top-up to decide stay on screen
            }}
          />
          <button type="button" className="nav-secondary" onClick={back}>
            {t.back}
          </button>
        </>
      ) : (
        <NewAccount
          today={today}
          notify={notify}
          balanceRequired={balanceRequired}
          alwaysOpen
          onDone={back}
          onCancel={back}
        />
      )}
    </section>
  );
}

/** Full edit of an existing account: name, bank and balance. A changed balance is written as a new checkpoint. */
export function AccountEditForm({
  a,
  today,
  onDone,
  onCancel,
}: {
  a: Account;
  today: string;
  onDone: () => void;
  onCancel?: () => void;
}) {
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: async (v: {
      bank: string;
      name: string;
      balance: number | null;
      creditLimit?: number | null;
    }) => {
      await api.updateAccount(a.id, {
        bank: v.bank,
        name: v.name,
        ...(v.creditLimit !== undefined ? { creditLimit: v.creditLimit } : {}),
      });
      const known = a.balanceKnown !== false;
      if (v.balance !== null && (!known || v.balance !== a.balance))
        await api.addCheckpoint(a.id, { balance: v.balance, asOf: today });
    },
    onSuccess: () => {
      for (const k of ["accounts", "resilience", "balance", "moneyPlan"])
        qc.invalidateQueries({ queryKey: [k] });
      onDone();
    },
  });
  return (
    <form
      className="nav-form"
      aria-label={`${ru.live.profile.editName}: ${a.name}`}
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const raw = String(f.get("balance") ?? "").trim();
        save.mutate({
          bank: String(f.get("bank")).trim(),
          name: String(f.get("name")).trim(),
          balance: raw === "" ? null : Number(raw),
          ...(f.has("creditLimit") ? { creditLimit: Number(f.get("creditLimit")) || null } : {}),
        });
      }}
    >
      <label className="nav-field">
        {ru.live.profile.bank}
        <input name="bank" required maxLength={80} defaultValue={a.bank} />
      </label>
      <label className="nav-field">
        {ru.live.profile.accountName}
        <input name="name" required maxLength={120} defaultValue={a.name} />
      </label>
      <label className="nav-field">
        {ru.fx.amountInAccount}
        <MoneyInput
          name="balance"
          step={0.01}
          defaultValue={a.balanceKnown === false ? "" : a.balance}
          placeholder={ru.common.unknown}
        />
      </label>
      {a.kind === "current" && (
        <label className="nav-field">
          {ru.dep.creditLimit}
          <MoneyInput name="creditLimit" min={0} step={0.01} defaultValue={a.creditLimit ?? ""} />
          <span className="nav-small">{ru.dep.creditLimitHint}</span>
        </label>
      )}
      <div className="nav-actions">
        <button className="nav-primary" disabled={save.isPending}>
          {ru.common.save}
        </button>
        {onCancel && (
          <button type="button" className="nav-secondary" onClick={onCancel}>
            {ru.common.cancel}
          </button>
        )}
      </div>
      {save.isError && (
        <p className="nav-error" role="alert">
          {save.error.message}
        </p>
      )}
    </form>
  );
}
