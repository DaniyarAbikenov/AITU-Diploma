import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import * as subs from "./mock-subs";
import * as m from "./mock";
import type * as T from "./types";
import { isProduction } from "@/shared/lib/env";
import { ApiError, http, type ErrorDebug } from "./http";

export { ApiError, http, type ErrorDebug };

/** VITE_API_MODE=real switches every call to the backend at VITE_API_URL (default /api/v1). */
export const API_MODE =
  isProduction() || (import.meta.env.VITE_API_MODE as string | undefined) === "real"
    ? "real"
    : "mock"; // production never serves mock data

const delay = (ms = 350) => new Promise((r) => setTimeout(r, ms));
async function call<R>(path: string, mock: () => R, init?: RequestInit): Promise<R> {
  if (API_MODE === "real") return http<R>(path, init);
  await delay();
  return structuredClone(mock());
}
type CustomReportArgs = {
  from: string;
  to: string;
  measure: T.CustomReport["measure"];
  group: T.CustomReport["group"];
  split: T.CustomReport["split"];
  withoutNeeds?: boolean;
  accountId?: string;
  minAmount?: number;
};
/** The mock API has no statement history: the screen says so. */
const emptySavings: T.SavingsStart = {
  potential: null,
  months: 0,
  cutShare: 0.2,
  potentialLines: [],
  places: [],
  categories: [],
  quickWins: [],
  groups: [],
  coffeeSuggestion: null,
  uncoveredShare: 0,
  step: null,
  done: [],
  weekly: false,
};
const body = (method: string, b: unknown): RequestInit => ({ method, body: JSON.stringify(b) });

/** A query string from the set values only. */
const qs = (o: Record<string, string | undefined>) => {
  const p = new URLSearchParams(Object.entries(o).filter((e): e is [string, string] => !!e[1]));
  return p.size ? `?${p}` : "";
};
/** What a file upload may carry besides the file: hide names before they are stored, keep the file when it fails. */
export type UploadOptions = { mask?: boolean; keepFile?: boolean };

export const api = {
  rates: () => call<T.Rates>("/rates", () => m.rates),
  me: () => call<T.User>("/me", () => m.db.me),
  updateMe: (patch: T.ProfilePatch) =>
    call<T.User>("/me", () => Object.assign(m.db.me, patch), body("PATCH", patch)),
  researchStatus: () =>
    call<T.ResearchStatus>("/research-share", () => ({
      on: false,
      consentAt: null,
      consentVersion: null,
      currentVersion: "",
      available: false,
      months: 0,
      lastAt: null,
    })),
  researchPreview: () =>
    call<{ row: T.ResearchRow | null }>("/research-share/preview", () => ({ row: null })),
  researchRows: () => call<{ rows: T.ResearchRow[] }>("/research-share/rows", () => ({ rows: [] })),
  researchAgree: () =>
    call<T.ResearchStatus>("/research-share", () => ({}) as T.ResearchStatus, { method: "POST" }),
  researchWithdraw: () =>
    call<{ deleted: number }>("/research-share", () => ({ deleted: 0 }), { method: "DELETE" }),
  sessions: () => call<T.AuthSessionInfo[]>("/auth/sessions", () => m.sessions),
  endSession: (id: string) =>
    call("/auth/sessions/" + id, () => m.endSession(id), { method: "DELETE" }),
  endOtherSessions: () =>
    call("/auth/sessions/others", () => m.endOtherSessions(), { method: "POST" }),
  endAllSessions: () => call("/auth/sessions/all", () => ({ ok: true }), { method: "POST" }),
  accounts: () => call<T.Account[]>("/accounts", () => m.accounts),
  savingsMasks: () => call<T.SavingsMask[]>("/savings-masks", () => m.savingsMasks),
  addSavingsMask: (pattern: string) =>
    call<T.SavingsMask[]>(
      "/savings-masks",
      () => m.addSavingsMask(pattern),
      body("POST", { pattern }),
    ),
  deleteSavingsMask: (id: string) =>
    call<T.SavingsMask[]>(`/savings-masks/${id}`, () => m.deleteSavingsMask(id), {
      method: "DELETE",
    }),
  createAccount: (a: T.AccountIn) =>
    call<T.Account>("/accounts", () => m.createAccount(a), body("POST", a)),
  updateAccount: (
    id: string,
    patch: Partial<
      Pick<T.Account, "bank" | "name" | "kind" | "confirmed" | "currency" | "countTopups">
    > &
      T.Availability & { goalId?: string | null },
  ) => call<T.Account>("/accounts/" + id, () => m.updateAccount(id, patch), body("PATCH", patch)),
  addCheckpoint: (
    id: string,
    cp: { balance: number; asOf: string; source?: "manual" | "statement" },
  ) =>
    call<T.Account>(`/accounts/${id}/checkpoints`, () => m.addCheckpoint(id, cp), body("POST", cp)),
  transactionsFor: (f: T.TxQuery) => {
    const p = new URLSearchParams();
    if (f.from) p.set("date_from", f.from);
    if (f.to) p.set("date_to", f.to);
    if (f.account) p.set("account", f.account);
    if (f.bank) p.set("bank", f.bank);
    if (f.unassigned) p.set("unassigned", "true");
    if (f.q) p.set("q", f.q);
    if (f.category) p.set("category", f.category);
    if (f.subcategory) p.set("subcategory", f.subcategory);
    return call<T.Transaction[]>("/transactions?" + p, () => m.filterTransactions(f));
  },
  transactionTotals: (f: T.TxQuery) => {
    const p = new URLSearchParams();
    if (f.from) p.set("date_from", f.from);
    if (f.to) p.set("date_to", f.to);
    if (f.account) p.set("account", f.account);
    if (f.bank) p.set("bank", f.bank);
    return call<T.TxTotals>("/transactions/totals?" + p, () => m.transactionTotals(f));
  },
  createTx: (t: T.TransactionIn) =>
    call<T.Transaction>("/transactions", () => m.createTx(t), body("POST", t)),
  updateTx: (id: string, patch: T.TransactionPatch) =>
    call<T.Transaction>("/transactions/" + id, () => m.updateTx(id, patch), body("PATCH", patch)),
  deleteTx: (id: string) =>
    call(
      "/transactions/" + id,
      () => {
        m.db.transactions = m.db.transactions.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  voidTx: (id: string, voided: boolean) =>
    call<T.Transaction>(
      `/transactions/${id}/${voided ? "void" : "restore"}`,
      () =>
        Object.assign(
          m.db.transactions.find((x) => x.id === id)!,
          { voided },
        ),
      { method: "POST" },
    ),
  txHistory: (id: string) => call<T.TransactionEdit[]>(`/transactions/${id}/history`, () => []),
  moveOperations: (fromId: string, toId: string) =>
    call(
      `/accounts/${fromId}/move-operations`,
      () => {
        m.db.transactions.forEach((t) => {
          if (t.accountId === fromId) t.accountId = toId;
        });
        return { ok: true };
      },
      body("POST", { targetAccountId: toId }),
    ),
  accountUsage: (id: string) =>
    call<T.AccountUsage>(`/accounts/${id}/usage`, () => m.accountUsage(id)),
  removeAccount: (id: string, c?: T.AccountDeleteChoice) => {
    const p = new URLSearchParams();
    if (c) {
      p.set("operations", c.operations);
      if (c.operations === "move") p.set("moveTo", c.moveTo);
      if (c.operations === "delete") p.set("confirmCount", String(c.confirmCount));
    }
    return call<T.AccountDeleteResult>(
      `/accounts/${id}${p.size ? `?${p}` : ""}`,
      () => m.removeAccount(id, c),
      { method: "DELETE" },
    );
  },
  attachOperations: (accountId: string, ids?: string[]) =>
    call<{ attached: number }>(
      "/transactions/attach",
      () => m.attachOperations(accountId, ids),
      body("POST", { accountId, ...(ids ? { ids } : {}) }),
    ),
  createTransfer: (tr: T.TransferIn) =>
    call<T.Transaction[]>("/transfers", () => m.createTransfer(tr), body("POST", tr)),
  pairTransfer: (p: T.TransferPairIn) =>
    call<T.Transaction[]>("/transfers/pair", () => m.pairTransfer(p), body("POST", p)),
  transferCandidates: () => call<T.TransferCandidate[]>("/transfers/candidates", () => []),
  manualDuplicates: () => call<T.ManualDuplicate[]>("/transactions/manual-duplicates", () => []),
  confirmManualDuplicate: (p: T.ManualDuplicate) =>
    call<{ ok: boolean }>(
      "/transactions/manual-duplicates/confirm",
      () => ({ ok: true }),
      body("POST", p),
    ),
  dismissManualDuplicate: (p: T.ManualDuplicate) =>
    call<{ ok: boolean }>(
      "/transactions/manual-duplicates/dismiss",
      () => ({ ok: true }),
      body("POST", p),
    ),
  linkTransfer: (outId: string, inId: string) =>
    call<T.Transaction[]>("/transfers/link", () => [], body("POST", { outId, inId })),
  setTxKind: (id: string, kind: T.TxKind | null, saveRule = false) =>
    call<T.Transaction>(
      `/transactions/${id}/kind`,
      () => m.setTxKind(id, kind, saveRule),
      body("PATCH", { kind, saveRule }),
    ),
  categories: () => call<T.Category[]>("/categories", () => m.listCategories()),
  subcategories: () => call<T.SubcategoryGroup[]>("/subcategories", () => subs.groups()),
  addSubcategory: (category: string, label: string, keywords: string[] = []) =>
    call<T.Subcategory>(
      "/subcategories/custom",
      () => subs.add(category, label, keywords),
      body("POST", { category, label, keywords }),
    ),
  updateSubcategory: (id: string, p: { label?: string; hidden?: boolean }) =>
    call<T.Subcategory>(
      `/subcategories/custom/${encodeURIComponent(id)}`,
      () => subs.update(id, p),
      body("PATCH", p),
    ),
  deleteSubcategory: (id: string) =>
    call(`/subcategories/custom/${encodeURIComponent(id)}`, () => subs.remove(id), {
      method: "DELETE",
    }),
  subBreakdown: (category: string) =>
    call<T.SubBreakdown>(`/categories/${encodeURIComponent(category)}/breakdown`, () =>
      subs.breakdown(category),
    ),
  subNotThis: (category: string, subId: string) =>
    call(
      `/categories/${encodeURIComponent(category)}/not-this`,
      () => subs.notThis(category, subId),
      body("POST", { subId }),
    ),
  subCard: (category: string) =>
    call<T.SubCard>(`/subcategories/survey/${encodeURIComponent(category)}`, () =>
      subs.card(category),
    ),
  subNext: (shown: number) =>
    call<{ card: T.SubCard | null }>(`/subcategories/survey/next?shown=${shown}`, () =>
      subs.next(shown),
    ),
  subAnswer: (category: string, choices: T.SubChoice[]) =>
    call(
      `/subcategories/survey/${encodeURIComponent(category)}/answer`,
      () => subs.answer(category, choices),
      body("POST", { choices }),
    ),
  subSkip: (category: string) =>
    call(`/subcategories/survey/${encodeURIComponent(category)}/skip`, () => subs.skip(category), {
      method: "POST",
    }),
  bindPlace: (merchant: string, subId: string | null) =>
    call("/merchant-subs", () => subs.bind(merchant, subId), body("PUT", { merchant, subId })),
  addCategory: (name: string) =>
    call<T.Category>("/categories", () => m.addCategory(name), body("POST", { name })),
  updateCategory: (id: string, p: T.CategoryPatch) =>
    call<T.Category>(`/categories/${id}`, () => m.updateCategory(id, p), body("PATCH", p)),
  reorderCategories: (ids: string[]) =>
    call<T.Category[]>("/categories/order", () => m.reorderCategories(ids), body("PUT", { ids })),
  deleteCategory: (id: string, moveTo?: string) =>
    call(
      `/categories/${id}${moveTo ? `?moveTo=${encodeURIComponent(moveTo)}` : ""}`,
      () => m.deleteCategory(id, moveTo),
      { method: "DELETE" },
    ),
  transactions: () => call<T.Transaction[]>("/transactions", () => m.db.transactions),
  recategorize: (id: string, categoryId: string) =>
    call(
      "/transactions/" + id,
      () => {
        const t = m.db.transactions.find((x) => x.id === id);
        if (t) {
          t.categoryId = categoryId;
          t.needsReview = false;
        }
        return t;
      },
      body("PATCH", { category: categoryId }),
    ),
  bulkCategorize: (merchant: string, categoryId: string) =>
    call(
      "/transactions/bulk-categorize",
      () => {
        m.db.transactions
          .filter((t) => t.merchant === merchant)
          .forEach((t) => {
            t.categoryId = categoryId;
            t.needsReview = false;
          });
        m.db.rules.push({ id: "r" + Date.now(), merchant, categoryId });
        return { ok: true };
      },
      body("POST", { merchant, category: categoryId }),
    ),
  /** Accept the shared registry's hint (the category becomes the person's choice) or hide it («Не то»). */
  answerHint: (id: string, accept: boolean) =>
    call<T.Transaction>(
      "/transactions/" + id + "/hint",
      () => {
        const t = m.db.transactions.find((x) => x.id === id);
        if (t && accept && t.hint) {
          t.categoryId = t.hint.categoryId;
          t.needsReview = false;
        }
        if (t) t.hint = null;
        return t as T.Transaction;
      },
      body("POST", { accept }),
    ),
  rules: () => call<T.MerchantRule[]>("/merchant-rules", () => m.db.rules),
  deleteRule: (id: string) =>
    call(
      "/merchant-rules/" + id,
      () => {
        m.db.rules = m.db.rules.filter((r) => r.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  previewStatement: (bank: string, file: File, opt: UploadOptions = {}) => {
    const form = new FormData();
    form.append("bank", bank);
    form.append("file", file);
    if (opt.mask) form.append("mask", "1");
    if (opt.keepFile) form.append("keepFile", "1");
    return call<T.ImportPreview>("/imports/preview", () => m.fakePreview(bank), {
      method: "POST",
      body: form,
    });
  },
  /** A statement that was read on the device: only the operations are sent, never the file. */
  previewParsed: (statement: T.ParsedStatementBody) =>
    call<T.ImportPreview>(
      "/imports/parsed/preview",
      () => m.fakePreview(statement.bank),
      body("POST", statement),
    ),
  importParsed: (statement: T.ParsedStatementBody) =>
    call<T.ImportReport>(
      "/imports/parsed",
      () => m.fakeImport(statement.bank),
      body("POST", statement),
    ),
  applyCertificate: (issuedOn: string, items: T.CertificateItem[], closedLoans: string[] = []) =>
    call<{ updated: number; created: number; closed: number }>(
      "/loans/certificate",
      () => ({ updated: 0, created: 0, closed: 0 }),
      body("POST", { issuedOn, items, closedLoans }),
    ),
  /** accountId: "auto" | "new" | an account id chosen in the preview. */
  importStatement: (bank: string, file?: File, accountId = "auto", opt: UploadOptions = {}) => {
    let init = body("POST", { bank });
    if (file) {
      const form = new FormData();
      form.append("bank", bank);
      form.append("file", file);
      form.append("accountId", accountId);
      if (opt.mask) form.append("mask", "1");
      if (opt.keepFile) form.append("keepFile", "1");
      init = { method: "POST", body: form };
    }
    return call<T.ImportReport>("/imports", () => m.fakeImport(bank), init);
  },
  /** Uploaded statements, newest first (the mock has none: demo data is not imported). */
  imports: () => call<T.ImportItem[]>("/imports", () => []),
  /** Statement -> account answers the person gave by hand; later statements of that card go there alone. */
  importLinks: () => call<T.StatementLink[]>("/imports/links", () => []),
  changeImportLink: (id: string, accountId: string) =>
    call<T.StatementLink>(`/imports/links/${id}`, () => ({}) as T.StatementLink, {
      method: "PATCH",
      body: JSON.stringify({ accountId }),
    }),
  resetImportLink: (id: string) =>
    call<{ ok: boolean }>(`/imports/links/${id}`, () => ({ ok: true }), { method: "DELETE" }),
  importUndoPreview: (id: string) =>
    call<T.ImportUndo>(`/imports/${id}/undo`, () => ({
      operations: 0,
      edited: 0,
      linked: 0,
      transfers: 0,
      checkpoint: false,
      removesAccount: false,
    })),
  /** Undo an import as if the statement was never uploaded; `count` is the number of its operations from the preview. */
  undoImport: (id: string, count: number) =>
    call<T.ImportUndo>(
      `/imports/${id}?confirmCount=${count}`,
      () => ({
        operations: 0,
        edited: 0,
        linked: 0,
        transfers: 0,
        checkpoint: false,
        removesAccount: false,
      }),
      { method: "DELETE" },
    ),
  summary: (month: string) =>
    call<T.DashboardSummary>(`/dashboard/summary?month=${month}`, () => m.summary(month)),
  /** Periods of the imported statements by account: the holes between them (the mock has no statements). */
  coverage: () =>
    call<T.Coverage>("/coverage", () => ({
      accounts: [],
      historyDays: 0,
      needDays: 90,
      enough: false,
    })),
  monthEnd: (range?: { from: string; to: string }) =>
    call<T.MonthEndForecast>(
      range ? `/forecast/month-end?from=${range.from}&to=${range.to}` : "/forecast/month-end",
      m.monthEnd,
    ),
  scenarioPresets: () => call<T.ScenarioPreset[]>("/scenarios/presets", () => []),
  scenarioRun: (shocks: T.Shock[]) =>
    call<T.ScenarioResult>(
      "/scenarios/run",
      () => ({ as_of: "", model_version: "", base: [], scenario: [], deltas: [] }),
      body("POST", { shocks, days: 90 }),
    ),
  balance: (days: number, to?: string) =>
    call<T.BalanceForecast>(`/forecast/balance?${to ? `to=${to}` : `days=${days}`}`, () =>
      m.balance(days),
    ),
  insights: () => call<T.Insight[]>("/insights", m.insights),
  dismissInsight: (id: string) =>
    call(
      `/insights/${id}/dismiss`,
      () => {
        m.db.dismissed.add(id);
        return { ok: true };
      },
      { method: "POST" },
    ),
  obligations: () => call<T.Obligation[]>("/obligations", () => m.db.obligations),
  obligationCandidates: () => call<T.ObligationCandidate[]>("/obligations/candidates", () => []),
  dismissObligationCandidate: (merchant: string, currency: T.Currency) =>
    call<{ ok: boolean }>(
      "/obligations/candidates/dismiss",
      () => ({ ok: true }),
      body("POST", { merchant, currency }),
    ),
  addObligation: (o: T.ObligationIn) =>
    call<T.Obligation>(
      "/obligations",
      () => {
        const parts = o.subItems?.length ? o.subItems : null;
        const n = {
          ...o,
          amount: parts ? parts.reduce((a, i) => a + i.amount, 0) : o.amount,
          subItems: parts,
          id: "o" + Date.now(),
          confirmed: true,
          rejected: false,
          categoryId: o.category ?? null,
        };
        m.db.obligations.push(n);
        return n;
      },
      body("POST", o),
    ),
  updateObligation: (id: string, patch: Partial<T.ObligationIn>) =>
    call<T.Obligation>(
      "/obligations/" + id,
      () => {
        const p = { ...patch } as Partial<T.Obligation>;
        if (patch.subItems) p.amount = patch.subItems.reduce((a, i) => a + i.amount, 0);
        if (patch.subItems && !patch.subItems.length) p.subItems = null;
        return Object.assign(
          m.db.obligations.find((x) => x.id === id)!,
          p,
        );
      },
      body("PATCH", patch),
    ),
  setObligationAmount: (id: string, month: string, amount: number) =>
    call<T.Obligation>(
      `/obligations/${id}/amounts/${month}`,
      () => m.setObligationAmount(id, month, amount),
      body("PUT", { amount }),
    ),
  deleteObligationAmount: (id: string, month: string) =>
    call<T.Obligation>(
      `/obligations/${id}/amounts/${month}`,
      () => m.setObligationAmount(id, month, null),
      { method: "DELETE" },
    ),
  deleteObligation: (id: string) =>
    call(
      "/obligations/" + id,
      () => {
        m.db.obligations = m.db.obligations.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  matchPreview: (pattern: string, obligationId?: string) =>
    call<T.MatchPreview>(
      "/obligations/match-preview",
      () => m.matchPreview(pattern, obligationId),
      body("POST", { pattern, obligationId }),
    ),
  addMatchRule: (id: string, pattern: string) =>
    call<T.Obligation>(
      `/obligations/${id}/match-rules`,
      () => m.saveMatchRule(id, pattern),
      body("POST", { pattern }),
    ),
  updateMatchRule: (id: string, ruleId: string, pattern: string) =>
    call<T.Obligation>(
      `/obligations/${id}/match-rules/${ruleId}`,
      () => m.saveMatchRule(id, pattern, ruleId),
      body("PATCH", { pattern }),
    ),
  deleteMatchRule: (id: string, ruleId: string) =>
    call<T.Obligation>(
      `/obligations/${id}/match-rules/${ruleId}`,
      () => m.deleteMatchRule(id, ruleId),
      { method: "DELETE" },
    ),
  obligationPayments: (id: string) =>
    call<T.ObligationPayment[]>(`/obligations/${id}/payments`, () => m.obligationPayments(id)),
  paymentHistory: (months: number) =>
    call<T.PaymentHistoryMonth[]>(`/obligations/payment-history?months=${months}`, () =>
      m.paymentHistory(months),
    ),
  markPaid: (id: string, month: string, paid: boolean) =>
    call<T.Obligation>(
      `/obligations/${id}/paid-months/${month}`,
      () => m.markPaid(id, month, paid),
      { method: paid ? "PUT" : "DELETE" },
    ),
  paymentCandidates: (id: string, query: string, limit: number) =>
    call<T.LinkCandidates>(
      `/obligations/${id}/payment-candidates?` +
        new URLSearchParams({ q: query, limit: String(limit) }),
      () => m.paymentCandidates(id, query, limit),
    ),
  pickPayment: (id: string, transactionId: string) =>
    call<T.Obligation>(
      `/obligations/${id}/payments`,
      () => m.pickPayment(id, transactionId),
      body("POST", { transactionId }),
    ),
  decideMatch: (id: string, txId: string, reject: boolean) =>
    call(
      `/obligations/${id}/payments/${txId}/${reject ? "reject" : "restore"}`,
      () => m.decideMatch(id, txId, reject),
      { method: "POST" },
    ),
  ruleVariables: () =>
    call<{ name: string; description: string }[]>("/rules/variables", () => m.ruleVariables),
  rulePreview: (r: T.RuleIn & { month?: string }) =>
    call<T.RulePreview>("/rules/preview", () => m.rulePreview(r), body("POST", r)),
  setRule: (type: "obligation" | "planned", id: string, r: T.RuleIn) =>
    call<T.RuleInfo>(`/rules/${type}/${id}`, () => m.setRule(type, id, r), body("PUT", r)),
  deleteAmountRule: (type: "obligation" | "planned", id: string) =>
    call(`/rules/${type}/${id}`, () => m.deleteAmountRule(type, id), { method: "DELETE" }),
  setOverride: (type: "obligation" | "planned", id: string, month: string, amount: number | null) =>
    call(`/overrides/${type}/${id}/${month}`, () => ({ ok: true }), body("PUT", { amount })),
  moneyPlan: () => call<T.MoneyPlan>("/money-plan", m.moneyPlan),
  /** «Могу ли я потратить»: the amount today against the limit (reads only). */
  spendCheck: (amount: number) =>
    call<T.SpendCheck>(`/money-plan/spend-check?amount=${encodeURIComponent(amount)}`, () =>
      m.spendCheck(amount),
    ),
  /** «Обновить данные»: the server forgets what it kept for this person; the screens then ask again. */
  refresh: () => call("/refresh", () => ({ ok: true }), body("POST", {})),
  setWindfall: (transactionId: string, include: boolean) =>
    call("/money-plan/windfall", () => ({ ok: true }), body("PUT", { transactionId, include })),
  setSpendStrategy: (strategy: T.SpendStrategyId | null) =>
    call("/money-plan/strategy", () => m.setSpendStrategy(strategy), body("PUT", { strategy })),
  explain: (id: string, ref?: string | null, log = false) => {
    const qs = [ref ? `ref=${encodeURIComponent(ref)}` : "", log ? "log=1" : ""]
      .filter(Boolean)
      .join("&");
    return call<T.Explain>(`/explain/${id}${qs ? `?${qs}` : ""}`, () => m.explain(id));
  },
  customReport: (a: CustomReportArgs) => {
    const qs = new URLSearchParams({
      from: a.from,
      to: a.to,
      measure: a.measure,
      group: a.group,
      split: a.split,
      ...(a.withoutNeeds ? { withoutNeeds: "true" } : {}),
      ...(a.accountId ? { accountId: a.accountId } : {}),
      ...(a.minAmount ? { minAmount: String(a.minAmount) } : {}),
    });
    return call<T.CustomReport>(`/reports/custom?${qs}`, () => ({
      from: a.from,
      to: a.to,
      measure: a.measure,
      group: a.group,
      split: a.split,
      buckets: [],
      rows: [],
      totals: [],
      total: 0,
      asOf: a.to,
    }));
  },
  savingsStart: () => call<T.SavingsStart>("/savings-start", () => emptySavings),
  savingsDone: (id: string) =>
    call<{ xp: number }>("/savings-start/done", () => ({ xp: 0 }), body("POST", { id })),
  savingsSkip: (id: string) => call("/savings-start/skip", () => ({}), body("POST", { id })),
  savingsTarget: (kind: "place" | "group" | "category", ref: string, limit: number) =>
    call<{ xp: number }>(
      "/savings-start/target",
      () => ({ xp: 0 }),
      body("PUT", { kind, ref, limit }),
    ),
  savingsUntarget: (id: number) =>
    call(`/savings-start/targets/${id}`, () => ({}), { method: "DELETE" }),
  savingsSubscription: (key: string, decision: "keep" | "cancel" | "not" | null) =>
    call<{ xp: number }>(
      "/savings-start/subscription",
      () => ({ xp: 0 }),
      body("PUT", { key, decision }),
    ),
  savingsMerge: (keys: string[], into: string, label: string | null) =>
    call("/savings-start/merge", () => ({}), body("PUT", { keys, into, label })),
  savingsHide: (keys: string[]) => call("/savings-start/hide", () => ({}), body("PUT", { keys })),
  savingsWeekly: (on: boolean) => call("/savings-start/weekly", () => ({}), body("PUT", { on })),
  savingsGroup: (label: string, keys: string[]) =>
    call<{ id: number }>("/savings-start/groups", () => ({ id: 0 }), body("POST", { label, keys })),
  path: () => call<T.PathState>("/path", () => m.pathState()),
  syncPath: () => call<T.PathSync>("/path/sync", () => m.pathSync(), { method: "POST" }),
  pathVisit: () =>
    call<T.PathSync>("/path/event", () => m.pathVisit(), {
      method: "POST",
      body: JSON.stringify({ type: "visit" }),
    }),
  setCompanionHidden: (companionHidden: boolean) =>
    call<T.PathState>(
      "/path/settings",
      () => m.pathHide(companionHidden),
      body("PATCH", { companionHidden }),
    ),
  planBasis: (month?: string) =>
    call<T.PlanBasis>("/profile/basis" + (month ? "?month=" + month : ""), () =>
      m.planBasis(month),
    ),
  addNeed: (n: T.DailyNeedIn) => call("/daily-needs", () => m.addNeed(n), body("POST", n)),
  updateNeed: (id: string, n: T.DailyNeedIn) =>
    call(
      "/daily-needs/" + id,
      () =>
        Object.assign(
          m.db.needs.find((x) => x.id === id)!,
          n,
        ),
      body("PUT", n),
    ),
  deleteNeed: (id: string) =>
    call(
      "/daily-needs/" + id,
      () => {
        m.db.needs = m.db.needs.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  allocationRules: () => call<T.AllocationRule[]>("/allocation-rules", () => m.db.allocationRules),
  saveAllocationRules: (r: T.AllocationRule[]) =>
    call<T.AllocationRule[]>("/allocation-rules", () => (m.db.allocationRules = r), body("PUT", r)),
  incomeAllocations: () =>
    call<T.IncomeAllocations>("/income-allocations", () => m.db.incomeAllocations),
  decideIncomeAllocation: (id: string, action: "confirm" | "skip" | "done") =>
    call(
      "/income-allocations/" + id,
      () => {
        m.db.incomeAllocations.proposals = m.db.incomeAllocations.proposals.filter(
          (p) => p.transactionId !== id,
        );
        return { ok: true };
      },
      body("POST", { action }),
    ),
  insightSettings: () => call<T.InsightSettings>("/insights/settings", () => m.insightSettings),
  updateInsightSettings: (patch: {
    thresholds?: Record<string, number | null>;
    sensitive?: Record<string, boolean>;
    reminders?: Record<string, boolean>;
  }) =>
    call<T.InsightSettings>(
      "/insights/settings",
      () => m.patchInsightSettings(patch),
      body("PATCH", patch),
    ),
  notifications: () => call<T.Notifications>("/notifications", () => ({ items: [], unread: 0 })),
  /** ids: the notifications to mark read; none marks every current one. */
  readNotifications: (ids?: string[]) =>
    call<T.Notifications>(
      "/notifications/read",
      () => ({ items: [], unread: 0 }),
      body("POST", { ids: ids ?? null }),
    ),
  feed: () => call<T.Feed>("/assistant/messages", () => ({ enabled: false, items: [], unread: 0 })),
  feedAction: (id: string, action: T.FeedAction, extra?: { plannedId?: number; amount?: number }) =>
    call<T.Feed>(
      `/assistant/messages/${id}/actions`,
      () => ({ enabled: false, items: [], unread: 0 }),
      body("POST", { action, ...extra }),
    ),
  setNudges: (enabled: boolean) =>
    call<T.Feed>(
      "/assistant/nudges",
      () => ({ enabled: false, items: [], unread: 0 }),
      body("PUT", { enabled }),
    ),
  paydayPlan: () =>
    call<T.PaydayPlan>("/assistant/plan", () => ({
      status: "off",
      applied: false,
      stages: [],
      heavy: [],
      variants: {},
      rows: [],
      split: null,
    })),
  paydayItemDone: (key: string) =>
    call<{ ok: boolean }>("/assistant/plan/done", () => ({ ok: true }), body("POST", { key })),
  applyPaydayPlan: (plan: T.PaydayApply) =>
    call<{ ok: boolean }>("/assistant/plan/apply", () => ({ ok: true }), body("POST", plan)),
  smartInsights: (surface: "dashboard" | "calendar" | "all" = "dashboard") =>
    call<T.SmartCard[]>(`/insights/smart?surface=${surface}`, () => m.db.smart),
  hideSmart: (key: string) =>
    call(
      "/insights/smart/hide",
      () => {
        m.db.smart = m.db.smart.filter((c) => c.key !== key);
        return { ok: true };
      },
      body("POST", { key }),
    ),
  snoozeSmart: (key: string, days = 3) =>
    call("/insights/smart/snooze", () => ({ ok: true }), body("POST", { key, days })),
  planned: () => call<T.PlannedPayment[]>("/planned-payments", () => m.db.planned),
  addPlanned: (p: T.PlannedIn) =>
    call<T.PlannedPayment>("/planned-payments", () => m.addPlanned(p), body("POST", p)),
  updatePlanned: (id: string, patch: T.PlannedPatch) =>
    call<T.PlannedPayment>(
      "/planned-payments/" + id,
      () => m.updatePlanned(id, patch),
      body("PATCH", patch),
    ),
  deletePlanned: (id: string) =>
    call(
      "/planned-payments/" + id,
      () => {
        m.db.planned = m.db.planned.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  settlePlanned: (id: string, s: T.SettleIn) =>
    call<T.PlannedPayment>(
      `/planned-payments/${id}/settle`,
      () => m.settlePlanned(id, s),
      body("POST", s),
    ),
  decideObligation: (id: string, d: T.Decision) =>
    call<T.Obligation>(
      "/obligations/" + id,
      () => m.decide(m.db.obligations, id, d),
      body("PATCH", d),
    ),
  dti: () => call<T.DtiPoint[]>("/obligations/dti-history", m.dtiHistory),
  dtiPayments: (month: string) =>
    call<T.DtiPayment[]>(`/obligations/dti-payments?month=${month}`, () => []),
  loans: () =>
    call<T.Loans>("/loans", () => ({
      items: [],
      debtLeft: null,
      known: 0,
      extraThisMonth: 0,
      unassigned: [],
    })),
  closeLoan: (id: string, on?: string) =>
    call<T.Loans>(
      `/loans/${id}/close`,
      () => {
        throw new Error("Доступно в режиме «Мои данные»");
      },
      body("POST", { on }),
    ),
  reopenLoan: (id: string) =>
    call<T.Loans>(
      `/loans/${id}/reopen`,
      () => {
        throw new Error("Доступно в режиме «Мои данные»");
      },
      { method: "POST" },
    ),
  prepayLoan: (
    id: string,
    b: { amount: number; afterPayments: number; mode: "term" | "payment"; on?: string },
  ) =>
    call<T.LoanPrepay>(
      `/loans/${id}/prepay`,
      () => {
        throw new Error("Расчёт доступен в режиме «Мои данные»");
      },
      body("POST", b),
    ),
  income: () => call<T.IncomeSource[]>("/income-sources", () => m.db.income),
  decideIncome: (id: string, d: T.Decision) =>
    call<T.IncomeSource>(
      "/income-sources/" + id,
      () => m.decide(m.db.income, id, d),
      body("PATCH", d),
    ),
  addIncome: (i: T.IncomeIn) =>
    call<T.IncomeSource>(
      "/income-sources",
      () => {
        const n = { ...i, id: "i" + Date.now(), confirmed: true, rejected: false };
        m.db.income.push(n);
        return n;
      },
      body("POST", i),
    ),
  updateIncome: (id: string, patch: Partial<T.IncomeIn> & { confirmed?: boolean }) =>
    call<T.IncomeSource>(
      "/income-sources/" + id,
      () =>
        Object.assign(
          m.db.income.find((x) => x.id === id)!,
          patch,
        ),
      body("PATCH", patch),
    ),
  deleteIncome: (id: string) =>
    call(
      "/income-sources/" + id,
      () => {
        m.db.income = m.db.income.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  receiptCandidates: (id: string, query: string, limit: number) =>
    call<T.LinkCandidates>(
      `/income-sources/${id}/receipt-candidates?` +
        new URLSearchParams({ q: query, limit: String(limit) }),
      () => m.receiptCandidates(id, query, limit),
    ),
  pickReceipt: (id: string, transactionId: string, period?: string) =>
    call<T.IncomeSource>(
      `/income-sources/${id}/receipts`,
      () => m.pickReceipt(id, transactionId, period),
      body("POST", { transactionId, ...(period ? { period } : {}) }),
    ),
  answerLate: (id: string, v: { period: string; answer: "delayed" | "ended"; until?: string }) =>
    call(`/income-sources/${id}/late`, () => ({ ok: true }), body("POST", v)),
  unlinkReceipt: (id: string, txId: string) =>
    call<T.IncomeSource>(
      `/income-sources/${id}/receipts/${txId}`,
      () => m.unlinkReceipt(id, txId),
      { method: "DELETE" },
    ),
  resilience: () => call<T.Resilience>("/resilience", m.resilience),
  radar: () => call<T.Radar>("/radar", m.radar),
  resilienceHistory: () =>
    call<{ month: string; score: number }[]>("/resilience/history", m.resilienceHistory),
  compare: (until: string, variants: T.IdeaDecision[][]) =>
    call<T.Comparison>(
      "/plan/compare",
      () => m.compare(until, variants.length),
      body("POST", { until, variants: variants.map((decisions) => ({ decisions })) }),
    ),
  features: () => call<T.Features>("/features", () => ({ on: {}, overview: "smart" as const })),
  siteState: () =>
    call<T.SiteState>("/features/public", () => ({
      announcement: null,
      maintenance: null,
      registration: null,
      passkeys: false,
      mail: false,
      oauth: [],
    })),
  assistant: () => call<T.Assistant>("/assistant", () => ({ questions: [], model: false })),
  ask: (question: string) =>
    call<T.AssistantAnswer>(
      "/assistant/ask",
      () => ({ question, answer: "", source: "template", asOf: "" }),
      body("POST", { question }),
    ),
  chatHistory: () => call<T.ChatHistory>("/assistant/chat/history", () => ({ items: [] })),
  chat: (text: string) =>
    call<T.AssistantChatAnswer>(
      "/assistant/chat",
      () => ({ answer: "", source: "template", tools: [], sources: [], asOf: "" }),
      body("POST", { text }),
    ),
  clearChat: () =>
    call<T.ChatHistory>("/assistant/chat/history", () => ({ items: [] }), { method: "DELETE" }),
  challenge: () => call<T.Challenge>("/challenge", () => ({ current: null, choices: [] })),
  startChallenge: (category: string, limit: number) =>
    call<T.Challenge>(
      "/challenge",
      () => ({ current: null, choices: [] }),
      body("POST", { category, limit }),
    ),
  stopChallenge: () =>
    call<T.Challenge>("/challenge", () => ({ current: null, choices: [] }), { method: "DELETE" }),
  monthStory: (month: string) =>
    call<T.MonthStory>(`/stories/month${qs({ month })}`, () => ({
      period: month,
      eligible: false,
      coverage: 0,
      cards: [],
    })),
  storyBanner: () => call<{ period: string | null }>("/stories/banner", () => ({ period: null })),
  storySeen: (period: string, completed: boolean) =>
    call<{ ok: boolean }>(
      "/stories/month/seen",
      () => ({ ok: true }),
      body("POST", { period, completed }),
    ),
  pushKey: () => call<{ key: string | null }>("/push/key", () => ({ key: null })),
  subscribePush: (endpoint: string) =>
    call<{ ok: boolean }>("/push/subscriptions", () => ({ ok: true }), body("POST", { endpoint })),
  personalInflation: () =>
    call<T.PersonalInflation>("/macro/personal-inflation", m.personalInflation),
  goals: () =>
    call<(T.Goal & { projection: T.GoalProjection })[]>("/goals", () =>
      m.db.goals.map((g) => m.goalView(g)),
    ),
  updateGoal: (id: string, patch: T.GoalPatch) =>
    call<T.Goal & { projection: T.GoalProjection }>(
      `/goals/${id}`,
      () => m.updateGoal(id, patch),
      body("PATCH", patch),
    ),
  prices: (city: string) =>
    call<T.Prices>(`/prices${qs({ city })}`, () => ({ city, minPeople: 3, rows: [] })),
  putPrice: (p: T.PriceIn) =>
    call<T.Prices>("/prices", () => ({ city: p.city, minPeople: 3, rows: [] }), {
      method: "PUT",
      body: JSON.stringify(p),
    }),
  deletePrice: (city: string, item: string) =>
    call<T.Prices>(`/prices${qs({ city, item })}`, () => ({ city, minPeople: 3, rows: [] }), {
      method: "DELETE",
    }),
  dreams: () => call<T.Dream[]>("/dreams", () => []),
  addDream: (d: T.DreamIn) => call<T.Dream>("/dreams", () => ({}) as T.Dream, body("POST", d)),
  deleteDream: (id: string) => call(`/dreams/${id}`, () => ({ ok: true }), { method: "DELETE" }),
  addDreamStage: (id: string, goalId: string) =>
    call<T.Dream>(`/dreams/${id}/stages`, () => ({}) as T.Dream, body("POST", { goalId })),
  removeDreamStage: (id: string, goalId: string) =>
    call<T.Dream>(`/dreams/${id}/stages/${goalId}`, () => ({}) as T.Dream, { method: "DELETE" }),
  addContribution: (goalId: string, c: T.ContributionIn) =>
    call(`/goals/${goalId}/contributions`, () => m.addContribution(goalId, c), body("POST", c)),
  addWithdrawal: (goalId: string, c: T.WithdrawalIn) =>
    call(`/goals/${goalId}/withdrawals`, () => m.addWithdrawal(goalId, c), body("POST", c)),
  deleteContribution: (goalId: string, id: string) =>
    call(`/goals/${goalId}/contributions/${id}`, () => m.deleteContribution(goalId, id), {
      method: "DELETE",
    }),
  setTxGoal: (txId: string, goalId: string | null) =>
    call<T.Transaction>(
      `/transactions/${txId}/goal`,
      () => m.setTxGoal(txId, goalId),
      body("PUT", { goalId }),
    ),
  addGoal: (g: Omit<T.Goal, "id">) => call("/goals", () => m.addGoal(g), body("POST", g)),
  deleteGoal: (id: string) =>
    call(
      "/goals/" + id,
      () => {
        m.db.goals = m.db.goals.filter((g) => g.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  assets: () => call<T.Asset[]>("/assets", () => m.db.assets),
  addAsset: (a: T.AssetIn) => call<T.Asset>("/assets", () => m.addAsset(a), body("POST", a)),
  updateAsset: (id: string, a: Partial<T.AssetIn>) =>
    call<T.Asset>("/assets/" + id, () => m.updateAsset(id, a), body("PATCH", a)),
  deleteAsset: (id: string) =>
    call(
      "/assets/" + id,
      () => {
        m.db.assets = m.db.assets.filter((x) => x.id !== id);
        return { ok: true };
      },
      { method: "DELETE" },
    ),
  capital: () => call<T.Capital>("/capital", m.capital),
  bankReport: (sections: T.ReportSection[]) =>
    call<T.BankReport>("/report/bank?sections=" + sections.join(","), () => m.bankReport(sections)),
  deleteAccount: (password: string) =>
    call("/me/delete-account", () => ({ ok: true }), body("POST", { password })),
  /** Everything stored about the person (JSON from the server, without the password hash). */
  giveConsent: () => call<T.User>("/me/consent", () => m.db.me, { method: "POST" }),
  mcpTokens: () =>
    call<T.McpTokens>("/assistant/mcp/tokens", () => ({ items: [], scopes: [], days: [], max: 0 })),
  createMcpToken: (b: { name: string; scopes: string[]; expiresInDays: 30 | 90 | 365 }) =>
    call<T.McpTokenCreated>(
      "/assistant/mcp/tokens",
      () => ({
        id: 0,
        name: b.name,
        prefix: "",
        scopes: b.scopes,
        createdAt: "",
        expiresAt: "",
        lastUsedAt: null,
        token: "",
      }),
      body("POST", b),
    ),
  revokeMcpToken: (id: number) =>
    call<T.McpTokens>(
      `/assistant/mcp/tokens/${id}`,
      () => ({ items: [], scopes: [], days: [], max: 0 }),
      { method: "DELETE" },
    ),
  mcpCalls: () => call<T.McpCalls>("/assistant/mcp/calls", () => ({ items: [] })),
  mcpOauthClient: (clientId: string, redirectUri: string) =>
    call<{ name: string; redirectHost: string }>(
      `/assistant/mcp/oauth/client?clientId=${encodeURIComponent(clientId)}&redirectUri=${encodeURIComponent(redirectUri)}`,
      () => ({ name: "", redirectHost: "" }),
    ),
  mcpOauthApprove: (b: {
    clientId: string;
    redirectUri: string;
    state: string;
    codeChallenge: string;
    codeChallengeMethod: string;
    scopes: string[];
    expiresInDays: number;
  }) =>
    call<{ redirectTo: string }>(
      "/assistant/mcp/oauth/approve",
      () => ({ redirectTo: "" }),
      body("POST", b),
    ),
  mcpOauthDeny: (b: { clientId: string; redirectUri: string; state: string }) =>
    call<{ redirectTo: string }>(
      "/assistant/mcp/oauth/deny",
      () => ({ redirectTo: "" }),
      body("POST", b),
    ),
  telegram: () =>
    call<T.TelegramStatus>("/me/telegram", () => ({
      configured: false,
      linked: false,
      linkedAt: null,
    })),
  linkTelegram: () =>
    call<T.TelegramLink>(
      "/me/telegram/link",
      () => ({ url: "https://t.me/", expiresAt: new Date(Date.now() + 6e5).toISOString() }),
      { method: "POST" },
    ),
  setTelegramTopics: (topics: T.TelegramTopics) =>
    call<T.TelegramStatus>(
      "/me/telegram",
      () => ({ configured: false, linked: false, linkedAt: null }),
      body("PATCH", topics),
    ),
  finishOnboarding: () => call("/me/onboarded", () => ({ ok: true }), body("POST", {})),
  sendEmailConfirmation: () => call("/auth/email/send", () => ({ ok: true }), body("POST", {})),
  confirmEmail: (token: string) =>
    call("/auth/email/confirm", () => ({ ok: true }), body("POST", { token })),
  forgotPassword: (email: string) =>
    call("/auth/password/forgot", () => ({ ok: true }), body("POST", { email })),
  resetPassword: (token: string, password: string) =>
    call("/auth/password/reset", () => ({ ok: true }), body("POST", { token, password })),
  identities: () => call<T.Identities>("/me/identities", () => ({ available: [], items: [] })),
  startIdentity: (key: string) =>
    call<{ url: string }>(`/me/identities/${key}/start`, () => ({ url: "" }), body("POST", {})),
  removeIdentity: (key: string) =>
    call(`/me/identities/${key}`, () => ({ ok: true }), { method: "DELETE" }),
  addEmail: (email: string) => call("/me/email", () => ({ ok: true }), body("POST", { email })),
  verifyAddedEmail: (code: string) =>
    call("/me/email/verify", () => ({ ok: true }), body("POST", { code })),
  passkeys: () => call<T.Passkeys>("/auth/passkeys", () => ({ enabled: false, items: [] })),
  passkeyOptions: () =>
    call<T.PasskeyOptions>(
      "/auth/passkeys/options",
      () => ({ challengeId: "", options: {} }),
      body("POST", {}),
    ),
  addPasskey: (challengeId: string, credential: unknown, name: string) =>
    call<T.Passkey>(
      "/auth/passkeys",
      () => ({ id: 0, name, createdAt: "", lastUsedAt: null }),
      body("POST", { challengeId, credential, name }),
    ),
  removePasskey: (id: number) =>
    call("/auth/passkeys/" + id, () => ({ ok: true }), { method: "DELETE" }),
  unlinkTelegram: () => call("/me/telegram", () => ({ ok: true }), { method: "DELETE" }),
  exportMyData: () => call<unknown>("/me/export", () => ({ mock: true })),
  /** What a file from `exportMyData` would bring into this (empty) account; changes nothing. */
  previewMyImport: (file: unknown) =>
    call<T.DataFileCounts>(
      "/me/import/preview",
      () => ({ accounts: 0, transactions: 0, payments: 0, goals: 0, other: 0, skipped: 0 }),
      body("POST", file),
    ),
  importMyData: (file: unknown) =>
    call<T.DataFileCounts>(
      "/me/import",
      () => ({ accounts: 0, transactions: 0, payments: 0, goals: 0, other: 0, skipped: 0 }),
      body("POST", file),
    ),
  deleteAllData: () =>
    call(
      "/me",
      () => {
        m.db.transactions = [];
        m.db.goals = [];
        m.db.assets = [];
        m.db.scenarios = [];
        return { ok: true };
      },
      { method: "DELETE" },
    ),
};

/** The heavy values are calculated when something changes (a write, a new day, the refresh button), not at every
 * opening of a screen or return to the window: they stay as they are until `invalidateQueries`. */
const KEPT = {
  staleTime: Infinity,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
} as const;

export const q = {
  /** The switches of /admin → «Функции»: asked again on focus and every 5 minutes, so an open page follows them. */
  features: queryOptions({
    queryKey: ["features"],
    queryFn: () => api.features(),
    staleTime: 60_000,
    refetchInterval: 300_000,
    retryOnMount: false, // many components read it: a failed read must not restart on each of them
    retry: false, // the screen must not wait on it: the defaults of the code apply until it answers
  }),
  identities: queryOptions({ queryKey: ["identities"], queryFn: () => api.identities() }),
  passkeys: queryOptions({ queryKey: ["passkeys"], queryFn: () => api.passkeys() }),
  siteState: queryOptions({
    queryKey: ["siteState"],
    queryFn: () => api.siteState(),
    staleTime: 60_000,
    refetchInterval: 120_000,
    retryOnMount: false,
    retry: 1,
  }),
  /** NBK publishes one official rate a day; the server re-reads it hourly, the page re-asks every 10 minutes. */
  assistant: queryOptions({ queryKey: ["assistant"], queryFn: api.assistant }),
  chatHistory: queryOptions({ queryKey: ["assistant", "chat"], queryFn: api.chatHistory }),
  challenge: queryOptions({ queryKey: ["challenge"], queryFn: api.challenge }),
  storyBanner: queryOptions({ queryKey: ["stories", "banner"], queryFn: api.storyBanner }),
  monthStory: (month: string) =>
    queryOptions({
      queryKey: ["stories", "month", month],
      queryFn: () => api.monthStory(month),
      staleTime: 60_000,
    }),
  pushKey: queryOptions({ queryKey: ["pushKey"], queryFn: api.pushKey, staleTime: Infinity }),
  rates: queryOptions({ queryKey: ["rates"], queryFn: api.rates, refetchInterval: 10 * 60 * 1000 }),
  me: queryOptions({ queryKey: ["me"], queryFn: api.me }),
  researchStatus: queryOptions({ queryKey: ["research", "status"], queryFn: api.researchStatus }),
  researchPreview: queryOptions({
    queryKey: ["research", "preview"],
    queryFn: api.researchPreview,
  }),
  researchRows: queryOptions({ queryKey: ["research", "rows"], queryFn: api.researchRows }),
  savingsMasks: queryOptions({
    queryKey: ["transactions", "savingsMasks"],
    queryFn: api.savingsMasks,
  }),
  accounts: queryOptions({ queryKey: ["accounts"], queryFn: api.accounts }),
  transactionsFor: (f: T.TxQuery) =>
    queryOptions({ queryKey: ["transactions", f], queryFn: () => api.transactionsFor(f) }),
  categories: queryOptions({
    queryKey: ["categories"],
    queryFn: api.categories,
    staleTime: Infinity,
  }),
  /** Under "subcategories": the register, the breakdowns and the survey are refreshed together. */
  subcategories: queryOptions({ queryKey: ["subcategories"], queryFn: api.subcategories }),
  subBreakdown: (category: string) =>
    queryOptions({
      queryKey: ["subcategories", "breakdown", category],
      queryFn: () => api.subBreakdown(category),
    }),
  subCard: (category: string) =>
    queryOptions({
      queryKey: ["subcategories", "card", category],
      queryFn: () => api.subCard(category),
      staleTime: Infinity,
      gcTime: 0,
    }),
  subNext: (shown: number) =>
    queryOptions({
      queryKey: ["subcategories", "next", shown],
      queryFn: () => api.subNext(shown),
      staleTime: Infinity,
    }),
  transactions: queryOptions({ queryKey: ["transactions"], queryFn: api.transactions }),
  /** Under "transactions": every write that changes operations refreshes the totals too. */
  transactionTotals: (f: T.TxQuery) =>
    queryOptions({
      queryKey: ["transactions", "totals", f],
      queryFn: () => api.transactionTotals(f),
    }),
  rules: queryOptions({ queryKey: ["rules"], queryFn: api.rules }),
  summary: (month: string) =>
    queryOptions({ queryKey: ["summary", month], queryFn: () => api.summary(month) }),
  coverage: queryOptions({ queryKey: ["transactions", "coverage"], queryFn: api.coverage }),
  /** Under "transactions": an import or its undo refreshes the list. */
  imports: queryOptions({ queryKey: ["transactions", "imports"], queryFn: api.imports }),
  importLinks: queryOptions({
    queryKey: ["transactions", "importLinks"],
    queryFn: api.importLinks,
  }),
  monthEnd: queryOptions({ queryKey: ["monthEnd"], queryFn: () => api.monthEnd(), ...KEPT }),
  monthEndRange: (from: string, to: string) =>
    queryOptions({
      queryKey: ["monthEnd", from, to],
      queryFn: () => api.monthEnd({ from, to }),
      ...KEPT,
    }),
  scenarioPresets: queryOptions({
    queryKey: ["scenarioPresets"],
    queryFn: api.scenarioPresets,
    ...KEPT,
  }),
  balance: (days: number) =>
    queryOptions({ queryKey: ["balance", days], queryFn: () => api.balance(days), ...KEPT }),
  /** to: the last day of the balance forecast, 7..180 days from today */
  balanceTo: (to: string, days: number) =>
    queryOptions({
      queryKey: ["balance", "to", to],
      queryFn: () => api.balance(days, to),
      ...KEPT,
    }),
  insights: queryOptions({ queryKey: ["insights"], queryFn: api.insights, ...KEPT }),
  obligations: queryOptions({ queryKey: ["obligations"], queryFn: api.obligations, ...KEPT }),
  obligationCandidates: queryOptions({
    queryKey: ["obligations", "candidates"],
    queryFn: api.obligationCandidates,
    ...KEPT,
  }),
  paymentCandidates: (id: string, query: string, limit: number) =>
    queryOptions({
      queryKey: ["obligations", id, "candidates", query, limit],
      queryFn: () => api.paymentCandidates(id, query, limit),
      placeholderData: keepPreviousData,
    }),
  paymentHistory: (months: number) =>
    queryOptions({
      queryKey: ["obligations", "history", months],
      queryFn: () => api.paymentHistory(months),
      placeholderData: keepPreviousData,
    }),
  obligationPayments: (id: string) =>
    queryOptions({
      queryKey: ["obligations", id, "payments"],
      queryFn: () => api.obligationPayments(id),
    }),
  dti: queryOptions({ queryKey: ["dti"], queryFn: api.dti }),
  loans: queryOptions({ queryKey: ["loans"], queryFn: api.loans }),
  income: queryOptions({ queryKey: ["income"], queryFn: api.income }),
  receiptCandidates: (id: string, query: string, limit: number) =>
    queryOptions({
      queryKey: ["income", id, "candidates", query, limit],
      queryFn: () => api.receiptCandidates(id, query, limit),
      placeholderData: keepPreviousData,
    }),
  resilience: queryOptions({ queryKey: ["resilience"], queryFn: api.resilience, ...KEPT }),
  radar: queryOptions({ queryKey: ["radar"], queryFn: api.radar, ...KEPT }),
  resilienceHistory: queryOptions({
    queryKey: ["resilienceHistory"],
    queryFn: api.resilienceHistory,
  }),
  personalInflation: queryOptions({
    queryKey: ["personalInflation"],
    queryFn: api.personalInflation,
  }),
  goals: queryOptions({ queryKey: ["goals"], queryFn: api.goals }),
  dreams: queryOptions({ queryKey: ["dreams"], queryFn: api.dreams }),
  assets: queryOptions({ queryKey: ["assets"], queryFn: api.assets }),
  capital: queryOptions({ queryKey: ["capital"], queryFn: api.capital }),
  manualDuplicates: queryOptions({
    queryKey: ["transactions", "manualDuplicates"],
    queryFn: api.manualDuplicates,
  }),
  transferCandidates: queryOptions({
    queryKey: ["transactions", "candidates"],
    queryFn: api.transferCandidates,
  }),
  ruleVariables: queryOptions({
    queryKey: ["ruleVariables"],
    queryFn: api.ruleVariables,
    staleTime: Infinity,
  }),
  dtiPayments: (month: string) =>
    queryOptions({ queryKey: ["dti", "payments", month], queryFn: () => api.dtiPayments(month) }),
  planBasis: (month?: string) =>
    queryOptions({
      queryKey: ["moneyPlan", "basis", month ?? ""],
      queryFn: () => api.planBasis(month),
    }),
  moneyPlan: queryOptions({ queryKey: ["moneyPlan"], queryFn: api.moneyPlan, ...KEPT }),
  customReport: (a: CustomReportArgs) =>
    queryOptions({
      queryKey: ["customReport", a],
      queryFn: () => api.customReport(a),
      placeholderData: keepPreviousData,
    }),
  savingsStart: queryOptions({
    queryKey: ["savingsStart"],
    queryFn: () => api.savingsStart(),
    ...KEPT,
  }),
  path: queryOptions({ queryKey: ["path"], queryFn: api.path }),
  explain: (id: string, ref?: string | null, log = false) =>
    queryOptions({
      queryKey: ["explain", id, ref ?? "", log],
      queryFn: () => api.explain(id, ref, log),
      retry: false,
    }),
  allocationRules: queryOptions({ queryKey: ["moneyPlan", "rules"], queryFn: api.allocationRules }),
  incomeAllocations: queryOptions({
    queryKey: ["moneyPlan", "income"],
    queryFn: api.incomeAllocations,
  }),
  insightSettings: queryOptions({ queryKey: ["insightSettings"], queryFn: api.insightSettings }),
  /** The bell: asked again every 5 minutes and after every write (MONEY_KEYS). */
  notifications: queryOptions({
    queryKey: ["notifications"],
    queryFn: api.notifications,
    refetchInterval: 5 * 60 * 1000,
  }),
  feed: queryOptions({
    queryKey: ["feed"],
    queryFn: api.feed,
    refetchInterval: 5 * 60 * 1000,
  }),
  paydayPlan: queryOptions({ queryKey: ["paydayPlan"], queryFn: api.paydayPlan }),
  smartInsights: (surface: "dashboard" | "calendar" | "all" = "dashboard") =>
    queryOptions({ queryKey: ["smart", surface], queryFn: () => api.smartInsights(surface) }),
  planned: queryOptions({ queryKey: ["planned"], queryFn: api.planned }),
  txHistory: (id: string) =>
    queryOptions({ queryKey: ["txHistory", id], queryFn: () => api.txHistory(id) }),
};
