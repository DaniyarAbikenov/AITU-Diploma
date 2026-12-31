import { useFeatures } from "@/shared/lib/features";
import { useEffect, useMemo, useState } from "react";
import { PersonalInflation } from "@/features/inflation";
import { PricesPanel } from "@/features/prices";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BarChart3, ChevronLeft, ChevronRight, Tags, Upload } from "lucide-react";
import { ReportBuilder } from "@/features/report";
import { q } from "@/shared/api/client";
import type { Transaction, TxKind } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";
import { MonthStoryButton } from "@/features/month-story";
import { formatDate } from "@/shared/lib/format";
import { PeriodInput } from "@/shared/ui/PeriodInput";
import { presetPeriod, type Period } from "@/shared/lib/period";
import { formatMonth, monthRange, recentMonths, txKind } from "@/shared/lib/navigator-live";
import { matchesMask } from "@/shared/lib/match-mask";
import { money } from "@/shared/model/model";
import { OperationsScreen, type HistoryView } from "@/widgets/operations";
import { Panel } from "@/shared/ui/shared";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { CategoriesView, useReviewCount, type CategoryTab } from "@/widgets/operations";
import { SurveyPrompt } from "@/features/categories";
import { useOnceParam, useReturn, useUrlParam } from "@/shared/routing/url-state";
import { anchorId } from "@/shared/lib/nav-target";
import { accountLabel } from "@/entities/account";
import { useRowCancel } from "@/features/plan-edit";
import { liveOpRows } from "@/entities/operation";
import { TxDialog } from "@/features/forms";
import { ImportPanel } from "@/features/import-statement";
import { ImportsPanel } from "@/features/import-statement";
import { needsDecision } from "@/shared/lib/regular-topup";
import { shareProblemOf } from "@/shared/lib/shared-file";
import {
  CompareMonths,
  CoveragePanel,
  ManualDuplicatesPanel,
  TransferPairsPanel,
} from "@/widgets/operations";
import type { LiveProps } from "@/shared/model/types";
import { Select } from "@/shared/ui/select";
import { Loading } from "@/shared/ui/kit";

const t = ru.live.transactions;
const KINDS = Object.keys(ru.txKind) as TxKind[];
/** "transfers": moves between own accounts and transfers to people the app has no account for. */
const isTransfer = (k: TxKind) => k === "transfer_own" || k === "transfer_third_party";
const ALL = "all";
const CUSTOM = "custom";
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Where an exact address (?focus=) leads on this screen when the block lives in a window or another section. */
type Arrival = { to: "categories"; tab: CategoryTab } | { to: "uploads" } | { to: "import" } | null;
function arrivalOf(focus: string | null): Arrival {
  if (focus === "review" || focus === "rules") return { to: "categories", tab: focus };
  if (focus === "categories") return { to: "categories", tab: "list" };
  if (focus === "imports") return { to: "uploads" };
  if (focus === "import") return { to: "import" };
  return null;
}
const focusNow = () =>
  typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("focus");

export function LiveTransactions({
  accounts,
  today,
  notify,
  go,
  sharedFile,
  onSharedTaken,
  importAsk = 0,
}: LiveProps & {
  /** «Импорт выписки» next to «Добавить операцию» was pressed while this screen is open: each press is a new number. */
  importAsk?: number;
  /** A PDF sent from another app (lib/shared-file.ts): goes to the import with its usual preview. */
  sharedFile?: File | null;
  /** The import has the file in memory: it is not handed over again when this screen opens next time. */
  onSharedTaken?: () => void;
}) {
  const features = useFeatures();
  const rowCancel = useRowCancel(notify);
  const months = useMemo(() => recentMonths(today), [today]);
  // the filters live in the address (?month=&bank=&account=&kind=&q=&review=1): a link from a hint arrives with them set
  const [monthParam, setMonthParam] = useUrlParam("month", months[0]),
    [bank, setBank] = useUrlParam("bank"),
    [account, setAccount] = useUrlParam("account"),
    [fromParam, setFrom] = useUrlParam("from"),
    [toParam, setTo] = useUrlParam("to"),
    [kindParam, setKind] = useUrlParam("kind"),
    [categoryParam, setCategory] = useUrlParam("category"),
    [subParam, setSubcategory] = useUrlParam("subcategory"),
    [search, setSearch] = useUrlParam("q"),
    [review, setReview] = useUrlParam("review"),
    [opId, setOpId] = useUrlParam("op"),
    [viewParam, setView] = useUrlParam("view");
  // any two days instead of a month: ?from=&to= (a month in the address is dropped then)
  const custom: Period | null =
    ISO_DAY.test(fromParam) && ISO_DAY.test(toParam) && fromParam <= toParam
      ? { from: fromParam, to: toParam }
      : null;
  const setMonth = (v: string) => {
    setFrom("");
    setTo("");
    setMonthParam(v);
  };
  const setCustom = (p: Period) => {
    setFrom(p.from);
    setTo(p.to);
  };
  const view =
    viewParam === "categories" ? "categories" : viewParam === "report" ? "report" : "operations";
  const waiting = useReviewCount();
  const month = monthParam === ALL || months.includes(monthParam) ? monthParam : months[0];
  const kind = kindParam === "transfers" || KINDS.includes(kindParam as TxKind) ? kindParam : "";
  // ?import=1: the shortcut «Загрузить выписку» of the installed app opens the import right away
  const importAsked = useOnceParam("import") === "1",
    shareError = shareProblemOf(useOnceParam("share_error"));
  useOnceParam("shared"); // the worker's mark that a file came; the file itself is in IndexedDB
  // ?back=<address>: the import was opened from another screen (a button on the overview); it returns there
  const way = useReturn();
  // a block named by ?focus= that lives in a window opens that window (useFocusTarget then lands on the block)
  const [arrival] = useState(() => arrivalOf(focusNow()));
  const [picked, setPicked] = useState<Transaction | null>(null),
    [importing, setImporting] = useState(importAsked || !!sharedFile || arrival?.to === "import"),
    [handed, setHanded] = useState<File | null>(sharedFile ?? null);
  const [catsTab, setCatsTab] = useState<CategoryTab>(
      // ?sub=<category> is the «Что внутри» window of the register
      arrival?.to === "categories"
        ? arrival.tab
        : typeof window !== "undefined" && new URLSearchParams(window.location.search).has("sub")
          ? "list"
          : "review",
    ),
    // a link with a filter or an operation shows them at once: the history window; the month alone is chosen above
    [historyOpen, setHistoryOpen] = useState(
      () =>
        arrival?.to === "uploads" ||
        (view === "operations" &&
          typeof window !== "undefined" &&
          /[?&](bank|account|kind|category|subcategory|q|review|op)=/.test(window.location.search)),
    ),
    [historyView, setHistoryView] = useState<HistoryView>(
      arrival?.to === "uploads" ? "uploads" : "operations",
    );
  // an old address of a categories block (?focus=review|rules|categories) opens the section that holds it now; the
  // list to check is shown for every month, as that address promised
  const toCategories = (tab: CategoryTab) => {
    setCatsTab(tab);
    setView("categories");
    if (tab === "review" && !new URLSearchParams(window.location.search).has("month"))
      setMonth(ALL);
  };
  useEffect(() => {
    if (arrival?.to === "categories") toCategories(arrival.tab);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- on arrival only
  }, []);
  useEffect(() => {
    if (importAsk) setImporting(true);
  }, [importAsk]);
  useEffect(() => {
    // back/forward or a link inside the app to a block of this screen while it is open
    const land = () => {
      const a = arrivalOf(focusNow());
      if (a?.to === "categories") toCategories(a.tab);
      else if (a?.to === "uploads") {
        setHistoryView("uploads");
        setHistoryOpen(true);
      } else if (a?.to === "import") setImporting(true);
    };
    window.addEventListener("popstate", land);
    return () => window.removeEventListener("popstate", land);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the setters do not change
  }, []);
  useEffect(() => {
    if (!sharedFile) return;
    // kept here while this screen is open; the navigator lets it go, so it is not handed over twice
    setHanded(sharedFile);
    setImporting(true);
    onSharedTaken?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per file
  }, [sharedFile]);
  const everything = month === ALL && !custom;
  // the comparison needs a real month: for "all months" it takes the latest one with data
  const compareMonth = (custom ? custom.to.slice(0, 7) : everything ? months[0] : month) ?? "";
  const span = custom ?? monthRange(everything ? months[0] : month);
  const monthly = useQuery({
    ...q.transactionsFor({
      ...span,
      bank: bank || undefined,
      account: account || undefined,
    }),
    enabled: !everything,
  });
  // income, spending and own moves of the month and filter: the server's (services/analytics.totals)
  const totalsQ = useQuery({
    ...q.transactionTotals({
      ...span,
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
  // an unknown value in the address is ignored once the lists that could name it are loaded
  const cats = useQuery(q.categories).data;
  const category = !cats || cats.some((c) => c.id === categoryParam) ? categoryParam : "";
  const groups = useQuery({ ...q.subcategories, enabled: !!category }).data;
  const subs = (groups?.find((g) => g.category === category)?.subcategories ?? []).filter(
    (x) => !x.hidden,
  );
  const subcategory =
    category && (!groups || subParam === "none" || subs.some((x) => x.id === subParam))
      ? subParam
      : "";
  // which operations belong to a subcategory only the server knows (marks, places, the catalogue)
  const subQ = useQuery({
    ...q.transactionsFor({
      ...(everything ? {} : span),
      bank: bank || undefined,
      account: account || undefined,
      category,
      subcategory,
    }),
    enabled: !!subcategory,
  });
  const inSub = new Set(subQ.data?.map((x) => x.id));
  // an archived category is offered only while the shown operations still carry it
  const used = new Set(query.data?.map((x) => x.categoryId));
  const offered = (cats ?? []).filter((c) => !c.hidden || used.has(c.id) || c.id === category);
  const rows = (query.data ?? []).filter(
    (x) =>
      (!kind || (kind === "transfers" ? isTransfer(txKind(x)) : txKind(x) === kind)) &&
      (!category || x.categoryId === category) &&
      (!subcategory || inSub.has(x.id)) &&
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
  const chosenRows = liveOpRows(
    rows,
    accounts,
    (x) => {
      setPicked(x);
      setOpId(x.id);
    },
    rowCancel.expense,
  ).map((r, i) => {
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
      {way.back && way.backTab && (
        <div className="nav-actions nv-ops-tools">
          <button className="nav-text-button" onClick={way.goBack}>
            <ArrowLeft size={16} /> {ru.tools.backTo(ru.tabs[way.backTab])}
          </button>
        </div>
      )}
      <div className="nv-month" role="group" aria-label={ru.opsTools.monthPicker}>
        <button
          type="button"
          aria-label={ru.opsTools.prevMonth}
          disabled={everything || !!custom || month === months[months.length - 1]}
          onClick={() => setMonth(months[months.indexOf(month) + 1])}
        >
          <ChevronLeft size={18} />
        </button>
        <Select
          aria-label={t.month}
          value={custom ? CUSTOM : month}
          onChange={(e) =>
            e.target.value === CUSTOM
              ? setCustom(presetPeriod("thisMonth", today, true))
              : setMonth(e.target.value)
          }
        >
          <option value={ALL}>{t.allMonths}</option>
          <option value={CUSTOM}>{ru.period.custom}</option>
          {months.map((m) => (
            <option key={m} value={m}>
              {formatMonth(m)}
            </option>
          ))}
        </Select>
        <button
          type="button"
          aria-label={ru.opsTools.nextMonth}
          disabled={everything || !!custom || month === months[0]}
          onClick={() => setMonth(months[months.indexOf(month) - 1])}
        >
          <ChevronRight size={18} />
        </button>
      </div>
      {custom && <PeriodInput value={custom} onChange={setCustom} max={today} past today={today} />}
      <Dialog open={view === "categories"} onOpenChange={(open) => !open && setView("")}>
        <DialogContent className="navigator nav-dialog nv-sheet-full" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{ru.opsTools.views.categories}</DialogTitle>
          </DialogHeader>
          <CategoriesView
            tab={catsTab}
            onTab={setCatsTab}
            month={month}
            onAllMonths={() => setMonth(ALL)}
            notify={notify}
          />
        </DialogContent>
      </Dialog>
      <Dialog open={view === "report"} onOpenChange={(open) => !open && setView("")}>
        <DialogContent className="navigator nav-dialog nv-sheet-full" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{ru.customReport.title}</DialogTitle>
          </DialogHeader>
          <ReportBuilder today={today} />
        </DialogContent>
      </Dialog>
      <OperationsScreen
        tools={
          <>
            {features.on("month_story") && (
              <MonthStoryButton month={everything || custom ? null : month} today={today} go={go} />
            )}
            <button
              type="button"
              className="nav-secondary nv-categories-button"
              onClick={() => setView("categories")}
            >
              <Tags size={16} /> <span>{ru.opsTools.views.categories}</span>
              {!!waiting && <span className="nv-tab-badge">{waiting}</span>}
            </button>
            <button
              type="button"
              className="nav-secondary nv-categories-button"
              onClick={() => setView("report")}
            >
              <BarChart3 size={16} /> <span>{ru.opsTools.views.report}</span>
            </button>
          </>
        }
        top={
          <>
            {!importing &&
              !everything &&
              !custom &&
              !query.isPending &&
              month === months[0] &&
              !query.data?.length && (
                <Panel title={ru.opsTools.emptyTitle} className="nv-ops-empty">
                  <p className="nav-small">{ru.opsTools.emptyText}</p>
                  <div className="nav-actions">
                    <button className="nav-primary" onClick={() => setImporting(true)}>
                      <Upload size={18} /> {ru.tools.importButton}
                    </button>
                  </div>
                </Panel>
              )}
          </>
        }
        prompt={!importing && features.on("survey") && <SurveyPrompt notify={notify} />}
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
          !!totals?.unconverted && (
            <p className="nv-hint">{ru.fx.unconverted(totals.unconverted)}</p>
          )
        }
        listTitle={`${ru.rest.misc.history} · ${custom ? `${formatDate(custom.from, true)} – ${formatDate(custom.to, true)}` : everything ? t.allMonths.toLowerCase() : formatMonth(month)}`}
        search={{ label: t.search, value: search, onChange: setSearch }}
        filters={
          <>
            <Select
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
            </Select>
            <Select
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
            </Select>
            <Select aria-label={t.kind} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">{t.allKinds}</option>
              <option value="transfers">{t.kindTransfers}</option>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ru.txKind[k]}
                </option>
              ))}
            </Select>
            <Select
              aria-label={t.category}
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setSubcategory("");
              }}
            >
              <option value="">{t.allCategories}</option>
              {offered.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
            {subs.length > 0 && (
              <Select
                aria-label={t.subcategory}
                value={subcategory}
                onChange={(e) => setSubcategory(e.target.value)}
              >
                <option value="">{t.allSubcategories}</option>
                {subs.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.label}
                  </option>
                ))}
                <option value="none">{t.noSubcategory}</option>
              </Select>
            )}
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
          query.isPending || (subcategory && subQ.isPending) ? (
            <Loading rows={2} h={44} />
          ) : query.isError || (subcategory && subQ.isError) ? (
            <p className="nav-error" role="alert">
              {(query.error ?? subQ.error)?.message}
            </p>
          ) : undefined
        }
        empty={{ title: t.empty, text: t.emptyHint }}
        history={{
          open: historyOpen,
          onOpen: setHistoryOpen,
          view: historyView,
          onView: setHistoryView,
        }}
        uploads={
          <ImportsPanel
            bare
            notify={notify}
            onReupload={() => {
              setHistoryOpen(false);
              setImporting(true);
            }}
          />
        }
        main={{
          title: ru.tools.compareTitle,
          content: <CompareMonths month={compareMonth} />,
        }}
        below={
          <>
            <CoveragePanel today={today} />
            <ManualDuplicatesPanel notify={notify} />
            <TransferPairsPanel notify={notify} />
            <PricesPanel />
            {features.on("personal_inflation") && (
              <PersonalInflation
                onSort={() => {
                  setCatsTab("review");
                  setMonth(ALL);
                  setView("categories");
                  window.scrollTo?.({ top: 0 });
                }}
              />
            )}
          </>
        }
      />
      <Dialog
        open={importing}
        onOpenChange={(v) => {
          setImporting(v);
          // opened from another screen: closing the window is the way back there
          if (!v && way.back) way.goBack();
        }}
      >
        <DialogContent
          className="navigator nav-dialog nv-tools-dialog nv-sheet-full"
          aria-describedby={undefined}
        >
          <DialogHeader>
            <DialogTitle>{ru.opsTools.importTitle}</DialogTitle>
          </DialogHeader>
          <div id={anchorId("import")} className="nv-import-body">
            <ImportPanel
              bare
              go={go}
              onDone={(r) => {
                // started elsewhere: back to that screen with a short summary; a report with warnings or a file
                // that did not go in stays open so it is read, and closing the window is the way back
                // a deposit that needs a monthly top-up leaves a goal and a payment to decide: stay on them
                if (!way.back || r.status === "failed" || r.warnings?.length || needsDecision(r))
                  return;
                notify(ru.accountWays.imported(r.parsed));
                way.goBack();
              }}
              initialFile={handed}
              initialError={shareError ? ru.pwa.shareError[shareError] : null}
            />
          </div>
        </DialogContent>
      </Dialog>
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
