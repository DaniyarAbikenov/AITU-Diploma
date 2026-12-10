import { useEffect, useMemo, useState } from "react";
import { PersonalInflation } from "./PersonalInflation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Upload } from "lucide-react";
import { q } from "@/api/client";
import type { Transaction, TxKind } from "@/api/types";
import { bankName, ru } from "@/i18n/ru";
import { formatMonth, monthRange, recentMonths, txKind } from "@/lib/navigator-live";
import { matchesMask } from "@/lib/match-mask";
import { money } from "../model";
import { OperationsScreen } from "../screens/OperationsScreen";
import { CategoriesPanel } from "./Categories";
import { useOnceParam, useReturn, useUrlParam } from "../url-state";
import { anchorId } from "@/lib/nav-target";
import { accountLabel } from "./account-label";
import { liveOpRows } from "./live-rows";
import { TxDialog } from "./forms";
import { ImportPanel } from "./ImportPanel";
import { ImportsPanel } from "./ImportsPanel";
import { needsDecision } from "@/lib/regular-topup";
import { shareProblemOf } from "@/lib/shared-file";
import {
  CompareMonths,
  CoveragePanel,
  ReviewPanel,
  RulesPanel,
  TransferPairsPanel,
} from "./LiveDataTools";
import type { LiveProps } from "./types";

const t = ru.live.transactions;
const KINDS = Object.keys(ru.txKind) as TxKind[];
/** "transfers": moves between own accounts and transfers to people the app has no account for. */
const isTransfer = (k: TxKind) => k === "transfer_own" || k === "transfer_third_party";
const ALL = "all";

export function LiveTransactions({
  accounts,
  today,
  notify,
  go,
  sharedFile,
  onSharedTaken,
}: LiveProps & {
  /** A PDF sent from another app (lib/shared-file.ts): goes to the import with its usual preview. */
  sharedFile?: File | null;
  /** The import has the file in memory: it is not handed over again when this screen opens next time. */
  onSharedTaken?: () => void;
}) {
  const months = useMemo(() => recentMonths(today), [today]);
  // the filters live in the address (?month=&bank=&account=&kind=&q=&review=1): a link from a hint arrives with them set
  const [monthParam, setMonth] = useUrlParam("month", months[0]),
    [bank, setBank] = useUrlParam("bank"),
    [account, setAccount] = useUrlParam("account"),
    [kindParam, setKind] = useUrlParam("kind"),
    [search, setSearch] = useUrlParam("q"),
    [review, setReview] = useUrlParam("review"),
    [opId, setOpId] = useUrlParam("op");
  const month = monthParam === ALL || months.includes(monthParam) ? monthParam : months[0];
  const kind = kindParam === "transfers" || KINDS.includes(kindParam as TxKind) ? kindParam : "";
  // ?import=1: the shortcut «Загрузить выписку» of the installed app opens the import right away
  const importAsked = useOnceParam("import") === "1",
    shareError = shareProblemOf(useOnceParam("share_error"));
  useOnceParam("shared"); // the worker's mark that a file came; the file itself is in IndexedDB
  // ?back=<address>: the import was opened from another screen (a button on the overview); it returns there
  const way = useReturn();
  const [picked, setPicked] = useState<Transaction | null>(null),
    [importing, setImporting] = useState(importAsked || !!sharedFile),
    [handed, setHanded] = useState<File | null>(sharedFile ?? null);
  useEffect(() => {
    if (!sharedFile) return;
    // kept here while this screen is open; the navigator lets it go, so it is not handed over twice
    setHanded(sharedFile);
    setImporting(true);
    onSharedTaken?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per file
  }, [sharedFile]);
  const everything = month === ALL;
  // the comparison needs a real month: for "all months" it takes the latest one with data
  const compareMonth = (everything ? months[0] : month) ?? "";
  const monthly = useQuery({
    ...q.transactionsFor({
      ...monthRange(everything ? months[0] : month),
      bank: bank || undefined,
      account: account || undefined,
    }),
    enabled: !everything,
  });
  // income, spending and own moves of the month and filter: the server's (services/analytics.totals)
  const totalsQ = useQuery({
    ...q.transactionTotals({
      ...monthRange(everything ? months[0] : month),
      bank: bank || undefined,
      account: account || undefined,
    }),
    enabled: !everything,
  });
  const allQ = useQuery(q.transactions); // also the other leg of a transfer, which may lie in another month
  const query = everything
    ? {
        isPending: allQ.isPending,
        isError: allQ.isError,
        error: allQ.error,
        data: allQ.data?.filter(
          (x) =>
            (!bank || accounts.find((a) => a.id === x.accountId)?.bank === bank) &&
            (!account || x.accountId === account),
        ),
      }
    : monthly;
  const banks = [...new Set(accounts.map((a) => a.bank))];
  const rows = (query.data ?? []).filter(
    (x) =>
      (!kind || (kind === "transfers" ? isTransfer(txKind(x)) : txKind(x) === kind)) &&
      (!review || (x.needsReview && !x.voided)) &&
      matchesMask(search, x.merchant),
  );
  // the other leg of a transfer: the operation with the same transfer group on the other account
  const legs = new Map<string, Transaction[]>();
  for (const x of allQ.data ?? [])
    if (x.transferGroup) legs.set(x.transferGroup, [...(legs.get(x.transferGroup) ?? []), x]);
  const pairOf = (x: Transaction) =>
    x.transferGroup ? (legs.get(x.transferGroup) ?? []).find((y) => y.id !== x.id) : undefined;
  const byAccount = new Map(accounts.map((a) => [a.id, a]));
  const openPair = (x: Transaction) => {
    const other = pairOf(x);
    if (!other) return;
    // show the pair where it lies: its month, marked in the list, and its card open
    const m = other.date.slice(0, 7);
    if (!everything && m !== month) setMonth(months.includes(m) ? m : ALL);
    setOpId(other.id);
    setPicked(other);
  };
  useEffect(() => {
    // ?op=<id>: the operation named in the address opens as soon as it is loaded
    if (!opId || picked?.id === opId) return;
    const found = (allQ.data ?? []).find((x) => x.id === opId);
    if (found) setPicked(found);
  }, [opId, allQ.data, picked?.id]);
  const totals = totalsQ.data;
  const figure = (n: number | undefined) => (n === undefined ? "…" : money(n));
  const chosenRows = liveOpRows(rows, accounts, (x) => {
    setPicked(x);
    setOpId(x.id);
  }).map((r, i) => {
    const tx = rows[i];
    const other = pairOf(tx);
    return {
      ...r,
      marked: tx.id === opId,
      pair: other
        ? {
            label: ru.live.transactions.pairOpen(
              other.accountId && byAccount.has(other.accountId)
                ? accountLabel(byAccount.get(other.accountId)!)
                : "—",
            ),
            onClick: () => openPair(tx),
          }
        : undefined,
    };
  });
  return (
    <>
      <OperationsScreen
        openOnArrival={
          typeof window !== "undefined" &&
          /[?&](month|bank|account|kind|q|review|op)=/.test(window.location.search)
        }
        top={
          <>
            <div className="nav-actions nv-import" id={anchorId("import")}>
              {way.back && way.backTab && (
                <button className="nav-text-button" onClick={way.goBack}>
                  <ArrowLeft size={16} /> {ru.tools.backTo(ru.tabs[way.backTab])}
                </button>
              )}
              <button
                className="nav-secondary"
                onClick={() => setImporting(!importing)}
                aria-expanded={importing}
              >
                <Upload size={16} /> {ru.tools.importButton}
              </button>
            </div>
            {(importing || (!query.isPending && month === months[0] && !query.data?.length)) && (
              <ImportPanel
                go={go}
                onDone={(r) => {
                  // started elsewhere: back to that screen with a short summary; a report with warnings or a file
                  // that did not go in stays open so it is read, and the way back is the button above
                  // a deposit that needs a monthly top-up leaves a goal and a payment to decide: stay on them
                  if (!way.back || r.status === "failed" || r.warnings?.length || needsDecision(r))
                    return;
                  notify(ru.accountWays.imported(r.parsed));
                  way.goBack();
                }}
                initialFile={handed}
                initialError={shareError ? ru.pwa.shareError[shareError] : null}
              />
            )}
          </>
        }
        figures={
          everything
            ? []
            : [
                { label: t.income, value: figure(totals?.income) },
                { label: t.expense, value: figure(totals?.expense) },
                { label: t.own, value: figure(totals?.own) },
              ]
        }
        figuresNote={
          <p className="nv-hint">
            {t.own}: {t.ownHint.charAt(0).toLowerCase() + t.ownHint.slice(1)}
            {!!totals?.unconverted && ` ${ru.fx.unconverted(totals.unconverted)}`}
          </p>
        }
        listTitle={`История операций · ${everything ? t.allMonths.toLowerCase() : formatMonth(month)}`}
        search={{ label: t.search, value: search, onChange: setSearch }}
        filters={
          <>
            <select aria-label={t.month} value={month} onChange={(e) => setMonth(e.target.value)}>
              <option value={ALL}>{t.allMonths}</option>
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
                    {accountLabel(a)}
                  </option>
                ))}
            </select>
            <select aria-label={t.kind} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">{t.allKinds}</option>
              <option value="transfers">{t.kindTransfers}</option>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ru.txKind[k]}
                </option>
              ))}
            </select>
            {review && (
              <span className="nv-chip">
                {t.reviewOnly}
                <button type="button" onClick={() => setReview("")} aria-label={t.reviewOff}>
                  ✕
                </button>
              </span>
            )}
          </>
        }
        rows={chosenRows}
        state={
          query.isPending ? (
            <p className="nav-small">{ru.common.loading}</p>
          ) : query.isError ? (
            <p className="nav-error" role="alert">
              {query.error?.message}
            </p>
          ) : undefined
        }
        empty={{ title: t.empty, text: t.emptyHint }}
        main={{
          title: compareMonth
            ? ru.tools.compareTitle(formatMonth(compareMonth))
            : ru.tools.compareTitleNoMonth,
          content: <CompareMonths month={compareMonth} />,
        }}
        below={
          <>
            <CoveragePanel />
            <ImportsPanel
              notify={notify}
              onReupload={() => {
                setImporting(true);
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            />
            <TransferPairsPanel notify={notify} />
            <ReviewPanel notify={notify} />
            <RulesPanel notify={notify} />
            <CategoriesPanel notify={notify} />
            <PersonalInflation />
          </>
        }
      />
      <TxDialog
        key={picked?.id ?? "none"}
        tx={picked}
        open={!!picked}
        accounts={accounts}
        today={today}
        pair={picked ? pairOf(picked) : undefined}
        onOpenPair={openPair}
        onClose={() => {
          setPicked(null);
          setOpId("");
        }}
        notify={notify}
      />
    </>
  );
}
