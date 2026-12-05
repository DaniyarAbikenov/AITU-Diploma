import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { q } from "@/api/client";
import type { Transaction, TxKind } from "@/api/types";
import { bankName, ru } from "@/i18n/ru";
import {
  formatMonth,
  monthRange,
  monthTotals,
  rateMap,
  recentMonths,
  txKind,
} from "@/lib/navigator-live";
import { matchesMask } from "@/lib/match-mask";
import { money } from "../model";
import { OperationsScreen } from "../screens/OperationsScreen";
import { CategoriesPanel } from "./Categories";
import { liveOpRows } from "./live-rows";
import { TxDialog } from "./forms";
import { ImportPanel } from "./ImportPanel";
import { CompareMonths, ReviewPanel, RulesPanel, TransferPairsPanel } from "./LiveDataTools";
import type { LiveProps } from "./types";

const t = ru.live.transactions;
const KINDS = Object.keys(ru.txKind) as TxKind[];

export function LiveTransactions({ accounts, today, notify }: LiveProps) {
  const months = useMemo(() => recentMonths(today), [today]);
  const [month, setMonth] = useState(months[0]),
    [bank, setBank] = useState(""),
    [account, setAccount] = useState(""),
    [kind, setKind] = useState(""),
    [search, setSearch] = useState(""),
    [picked, setPicked] = useState<Transaction | null>(null),
    [importing, setImporting] = useState(false);
  const range = monthRange(month);
  const query = useQuery(
    q.transactionsFor({ ...range, bank: bank || undefined, account: account || undefined }),
  );
  const banks = [...new Set(accounts.map((a) => a.bank))];
  const rows = (query.data ?? []).filter(
    (x) => (!kind || txKind(x) === kind) && matchesMask(search, x.merchant),
  );
  const rates = useQuery(q.rates);
  const totals = monthTotals(query.data ?? [], rateMap(rates.data?.rates));
  return (
    <>
      <OperationsScreen
        top={
          <>
            <div className="nav-actions nv-import">
              <button
                className="nav-secondary"
                onClick={() => setImporting(!importing)}
                aria-expanded={importing}
              >
                <Upload size={16} /> {ru.tools.importButton}
              </button>
            </div>
            {(importing || (!query.isPending && month === months[0] && !query.data?.length)) && (
              <ImportPanel />
            )}
          </>
        }
        figures={[
          { label: t.income, value: money(totals.income) },
          { label: t.expense, value: money(totals.expense) },
          { label: t.own, value: money(totals.own) },
        ]}
        figuresNote={
          <p className="nv-hint">
            {t.own}: {t.ownHint.charAt(0).toLowerCase() + t.ownHint.slice(1)}
            {totals.unconverted > 0 && ` ${ru.fx.unconverted(totals.unconverted)}`}
          </p>
        }
        listTitle={`История операций · ${formatMonth(month)}`}
        search={{ label: t.search, value: search, onChange: setSearch }}
        filters={
          <>
            <select aria-label={t.month} value={month} onChange={(e) => setMonth(e.target.value)}>
              {months.map((m) => (
                <option key={m} value={m}>
                  {formatMonth(m)}
                </option>
              ))}
            </select>
            <select
              aria-label={t.bank}
              value={bank}
              onChange={(e) => {
                setBank(e.target.value);
                setAccount("");
              }}
            >
              <option value="">{t.allBanks}</option>
              {banks.map((b) => (
                <option key={b} value={b}>
                  {bankName(b)}
                </option>
              ))}
            </select>
            <select
              aria-label={t.account}
              value={account}
              onChange={(e) => setAccount(e.target.value)}
            >
              <option value="">{t.allAccounts}</option>
              {accounts
                .filter((a) => !bank || a.bank === bank)
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {bankName(a.bank)} · {a.name}
                  </option>
                ))}
            </select>
            <select aria-label={t.kind} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">{t.allKinds}</option>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ru.txKind[k]}
                </option>
              ))}
            </select>
          </>
        }
        rows={liveOpRows(rows, accounts, setPicked)}
        state={
          query.isPending ? (
            <p className="nav-small">{ru.common.loading}</p>
          ) : query.isError ? (
            <p className="nav-error" role="alert">
              {query.error.message}
            </p>
          ) : undefined
        }
        empty={{ title: t.empty, text: t.emptyHint }}
        aside={{
          title: "Сравнение расходов по категориям",
          content: <CompareMonths month={month} />,
        }}
        below={
          <>
            <TransferPairsPanel notify={notify} />
            <ReviewPanel notify={notify} />
            <RulesPanel notify={notify} />
            <CategoriesPanel notify={notify} />
          </>
        }
      />
      <TxDialog
        key={picked?.id ?? "none"}
        tx={picked}
        open={!!picked}
        accounts={accounts}
        today={today}
        onClose={() => setPicked(null)}
        notify={notify}
      />
    </>
  );
}
