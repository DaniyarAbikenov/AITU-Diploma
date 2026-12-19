import { enteredAmount, todayIn, daysBetween } from "@/lib/safe-to-spend";
// In-memory mock backend with deterministic fixtures. Used when VITE_API_MODE !== "real".
import { maskTooShort, matchesMask } from "@/lib/match-mask";
import type {
  Account,
  AccountDeleteChoice,
  AccountDeleteResult,
  AccountUsage,
  BalancePoint,
  Category,
  ContributionIn,
  CityPrice,
  DashboardSummary,
  DtiPoint,
  Goal,
  GoalPatch,
  GoalProjection,
  ImportReport,
  IncomeSource,
  Insight,
  MacroIndicator,
  MerchantRule,
  LinkCandidates,
  SavingsMask,
  PaymentHistoryMonth,
  MatchPreview,
  MonthEndForecast,
  BalanceForecast,
  Obligation,
  ObligationPayment,
  ObligationsCalendar,
  PersonalInflation,
  Resilience,
  SavedScenario,
  ScenarioPreset,
  ScenarioResult,
  Shock,
  Transaction,
  User,
  AccountIn,
  TxKind,
  TxQuery,
  Decision,
  Comparison,
  ImportPreview,
  SmartCard,
  InsightSettings,
  DailyNeed,
  DailyNeedIn,
  MoneyPlan,
  SpendStrategies,
  SpendStrategyId,
  AllocationRule,
  IncomeAllocations,
  PlanBasis,
  RuleIn,
  RuleInfo,
  RulePreview,
  Rates,
  TransactionIn,
  TransferIn,
  TransferPairIn,
  TransactionPatch,
  PlannedPayment,
  PlannedIn,
  PlannedPatch,
  SettleIn,
  Asset,
  AssetIn,
  Capital,
  BankReport,
  ReportSection,
} from "./types";
import { mockMoney, mockTotals } from "./mock-money";

export const AS_OF = "2026-10-19";
export const MODEL_VERSION = "fc-2.3.1";

function rng(seed: number) {
  let s = seed;
  return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
}
const iso = (d: Date) => d.toISOString().slice(0, 10);
const addDays = (isoDate: string, n: number) => {
  const d = new Date(isoDate + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return iso(d);
};

export const categories: Category[] = [
  { id: "food", name: "Продукты", color: "chart-1" },
  { id: "cafe", name: "Кафе и доставка", color: "chart-2" },
  { id: "transport", name: "Транспорт", color: "chart-3" },
  { id: "housing", name: "Жильё и ЖКУ", color: "chart-4" },
  { id: "credit", name: "Кредиты и рассрочки", color: "chart-5" },
  { id: "health", name: "Здоровье", color: "chart-3" },
  { id: "education", name: "Образование", color: "chart-4" },
  { id: "shopping", name: "Покупки", color: "chart-2" },
  { id: "transfers", name: "Переводы", color: "chart-5" },
  { id: "income", name: "Доход", color: "chart-3" },
  { id: "savings", name: "Накопления", color: "chart-2" },
  { id: "other", name: "Другое", color: "chart-5" },
];

const SYSTEM_CATEGORIES = ["income", "transfers", "savings", "other"];
// the server's default list of necessary categories (backend/app/catalog.ESSENTIAL); the mock keeps the user's switch
const ESSENTIAL_CATEGORIES = [
  "food",
  "transport",
  "housing",
  "health",
  "credit",
  "taxes",
  "education",
];
const essentialSet: Record<string, boolean> = {};
const usedCategory = (id: string) =>
  db.transactions.filter((t) => t.categoryId === id).length +
  db.rules.filter((r) => r.categoryId === id).length;
export function listCategories(): Category[] {
  return categories.map(withFlags);
}
function withFlags(c: Category): Category {
  const essentialDefault = ESSENTIAL_CATEGORIES.includes(c.id);
  return {
    ...c,
    system: SYSTEM_CATEGORIES.includes(c.id),
    used: usedCategory(c.id),
    essentialDefault,
    essential: essentialSet[c.id] ?? essentialDefault,
  };
}
export function addCategory(name: string): Category {
  if (categories.some((c) => c.name.toLowerCase() === name.toLowerCase()))
    throw new Error(`Категория «${name}» уже есть`);
  const c: Category = { id: "u" + Date.now(), name, color: "chart-1", custom: true, hidden: false };
  categories.push(c);
  return c;
}
export function updateCategory(
  id: string,
  p: { name?: string | null; hidden?: boolean; essential?: boolean | null },
): Category {
  const c = categories.find((x) => x.id === id)!;
  if (p.name !== undefined) {
    const usual = c.builtinName ?? c.name;
    if (!c.custom) c.builtinName = p.name === null || p.name === usual ? null : usual;
    c.name = p.name ?? usual;
  }
  if (p.hidden !== undefined) c.hidden = p.hidden;
  if (p.essential === null) delete essentialSet[id];
  else if (p.essential !== undefined) essentialSet[id] = p.essential;
  return withFlags(c);
}
export function reorderCategories(ids: string[]): Category[] {
  const rank = (c: Category) => {
    const i = ids.indexOf(c.id);
    return i < 0 ? ids.length : i;
  };
  categories.sort((a, b) => rank(a) - rank(b));
  return listCategories();
}
export let sessions: import("./types").AuthSessionInfo[] = [
  {
    id: "s-this",
    device: "Этот браузер (демо)",
    createdAt: new Date().toISOString(),
    expiresAt: new Date(Date.now() + 864e5).toISOString(),
    current: true,
  },
  {
    id: "s-phone",
    device: "Safari · iPhone",
    createdAt: new Date(Date.now() - 36e5 * 5).toISOString(),
    expiresAt: new Date(Date.now() + 864e5).toISOString(),
    current: false,
  },
];
export const endSession = (id: string) => {
  sessions = sessions.filter((s) => s.id !== id);
  return { ok: true };
};
export const endOtherSessions = () => {
  sessions = sessions.filter((s) => s.current);
  return { ok: true };
};
export function deleteCategory(id: string, moveTo?: string) {
  if (usedCategory(id) && !moveTo)
    throw new Error("В категории есть записи: выберите, куда их перенести");
  for (const t of db.transactions) if (t.categoryId === id) t.categoryId = moveTo!;
  for (const r of db.rules) if (r.categoryId === id) r.categoryId = moveTo!;
  categories.splice(
    categories.findIndex((c) => c.id === id),
    1,
  );
  return { ok: true };
}

const MERCHANTS: [string, string, number, number][] = [
  ["Magnum Cash&Carry", "food", 4000, 22000],
  ["Small", "food", 1500, 9000],
  ["Galmart", "food", 5000, 30000],
  ["Glovo", "cafe", 2500, 9000],
  ["Wolt", "cafe", 3000, 8000],
  ["Coffee Boom", "cafe", 1200, 3500],
  ["Yandex Go", "transport", 900, 4500],
  ["Onay", "transport", 200, 2000],
  ["Helios АЗС", "transport", 8000, 18000],
  ["Europharma", "health", 2000, 15000],
  ["Kaspi Магазин", "shopping", 6000, 60000],
  ["Wildberries", "shopping", 3000, 25000],
  ["Перевод Айгерим С.", "transfers", 5000, 40000],
  ["ИП Нурлан К.", "other", 2000, 15000],
];

export const accounts: Account[] = [
  { id: "acc-kaspi", bank: "Kaspi Bank", name: "Kaspi Gold", currency: "KZT", balance: 486_300 },
  { id: "acc-halyk", bank: "Halyk Bank", name: "Halyk карта", currency: "KZT", balance: 212_000 },
];

function genTransactions(): Transaction[] {
  const r = rng(42);
  const out: Transaction[] = [];
  let id = 1;
  for (let day = -110; day <= 0; day++) {
    const date = addDays(AS_OF, day);
    const n = Math.floor(r() * 4);
    for (let k = 0; k < n; k++) {
      const [merchant, cat, lo, hi] = MERCHANTS[Math.floor(r() * MERCHANTS.length)];
      const unsure = r() < 0.08;
      out.push({
        id: `t${id++}`,
        date,
        amount: -Math.round((lo + r() * (hi - lo)) / 10) * 10,
        currency: "KZT",
        merchant,
        categoryId: unsure ? "other" : cat,
        accountId: r() < 0.75 ? "acc-kaspi" : "acc-halyk",
        needsReview: unsure,
      });
    }
    const dom = new Date(date + "T00:00:00Z").getUTCDate();
    if (dom === 5)
      out.push({
        id: `t${id++}`,
        date,
        amount: 620_000,
        currency: "KZT",
        merchant: "ТОО «Технодом» — зарплата",
        categoryId: "income",
        accountId: "acc-kaspi",
        needsReview: false,
      });
    if (dom === 20)
      out.push({
        id: `t${id++}`,
        date,
        amount: 180_000,
        currency: "KZT",
        merchant: "ТОО «Технодом» — аванс",
        categoryId: "income",
        accountId: "acc-kaspi",
        needsReview: false,
      });
    if (dom === 1)
      out.push({
        id: `t${id++}`,
        date,
        amount: -220_000,
        currency: "KZT",
        merchant: "Аренда квартиры",
        categoryId: "housing",
        accountId: "acc-kaspi",
        needsReview: false,
      });
    if (dom === 10)
      out.push({
        id: `t${id++}`,
        date,
        amount: -54_300,
        currency: "KZT",
        merchant: "Kaspi Рассрочка — iPhone",
        categoryId: "credit",
        accountId: "acc-kaspi",
        needsReview: false,
      });
    if (dom === 15)
      out.push({
        id: `t${id++}`,
        date,
        amount: -87_500,
        currency: "KZT",
        merchant: "Halyk Кредит наличными",
        categoryId: "credit",
        accountId: "acc-halyk",
        needsReview: false,
      });
    if (dom === 12)
      out.push({
        id: `t${id++}`,
        date,
        amount: -28_400,
        currency: "KZT",
        merchant: "Алсеко ЖКУ",
        categoryId: "housing",
        accountId: "acc-halyk",
        needsReview: false,
      });
  }
  return out.sort((a, b) => (a.date < b.date ? 1 : -1));
}

export const db = {
  transactions: genTransactions(),
  rules: [{ id: "r1", merchant: "Glovo", categoryId: "cafe" }] as MerchantRule[],
  obligations: [
    {
      id: "o1",
      name: "Аренда квартиры",
      kind: "rent",
      amount: 220_000,
      dayOfMonth: 1,
      confirmed: true,
    },
    {
      id: "o2",
      detected: true,
      name: "Kaspi Рассрочка — iPhone",
      kind: "installment",
      amount: 54_300,
      dayOfMonth: 10,
      endsAt: "2027-04",
      confirmed: false,
    },
    {
      id: "o3",
      detected: true,
      name: "Halyk Кредит наличными",
      kind: "credit",
      amount: 87_500,
      dayOfMonth: 15,
      endsAt: "2028-02",
      confirmed: false,
    },
    {
      id: "o4",
      detected: true,
      name: "Алсеко ЖКУ",
      kind: "utility",
      amount: 28_400,
      dayOfMonth: 12,
      confirmed: false,
    },
    {
      id: "o5",
      detected: true,
      name: "Yandex Plus",
      kind: "subscription",
      amount: 2_490,
      dayOfMonth: 3,
      confirmed: false,
    },
  ] as Obligation[],
  income: [
    {
      id: "i1",
      detected: true,
      name: "Зарплата — ТОО «Технодом»",
      amount: 620_000,
      dayOfMonth: 5,
      confirmed: false,
    },
    {
      id: "i2",
      detected: true,
      name: "Аванс — ТОО «Технодом»",
      amount: 180_000,
      dayOfMonth: 20,
      confirmed: false,
    },
  ] as IncomeSource[],
  goals: [
    {
      id: "g1",
      name: "Подушка безопасности",
      target: 2_400_000,
      saved: 860_000,
      monthly: 90_000,
      deadline: "2027-12",
    },
    {
      id: "g2",
      name: "Отпуск в Турции",
      target: 900_000,
      saved: 310_000,
      monthly: 60_000,
      deadline: "2027-06",
    },
  ] as Goal[],
  assets: [] as Asset[],
  scenarios: [] as SavedScenario[],
  dismissed: new Set<string>(),
  planned: [] as PlannedPayment[],
  dti: null as DtiPoint[] | null,
  smart: [] as SmartCard[],
  needs: [] as DailyNeed[],
  allocationRules: [] as AllocationRule[],
  incomeAllocations: { proposals: [], confirmed: [] } as IncomeAllocations,
  setAside: null as MoneyPlan["setAside"] | null,
  me: {
    id: "u1",
    email: "mock@example.com",
    name: "Айгерим",
    city: "Алматы",
    currency: "KZT",
    timezone: "Asia/Almaty",
    plannedIncome: null,
    essentialExpenses: null,
    workHours: null,
  } as User,
};

export const rates: Rates = {
  base: "KZT",
  source: "Национальный банк РК, официальный курс (nationalbank.kz)",
  rates: [
    {
      currency: "USD",
      rate: 452.59,
      rateDate: AS_OF,
      fetchedAt: null,
      source: "demo-seed",
      stale: true,
    },
    {
      currency: "EUR",
      rate: 492.1,
      rateDate: AS_OF,
      fetchedAt: null,
      source: "demo-seed",
      stale: true,
    },
    {
      currency: "RUB",
      rate: 5.61,
      rateDate: AS_OF,
      fetchedAt: null,
      source: "demo-seed",
      stale: true,
    },
  ],
};

/** Mock of the savings masks: the server also recounts the operations as spending. */
export let savingsMasks: SavingsMask[] = [];
export function addSavingsMask(pattern: string): SavingsMask[] {
  const operations = db.transactions.filter(
    (t) => t.amount < 0 && !t.voided && matchesMask(pattern, t.merchant),
  ).length;
  savingsMasks = [...savingsMasks, { id: "sm" + Date.now(), pattern, operations }];
  return savingsMasks;
}
export function deleteSavingsMask(id: string): SavingsMask[] {
  savingsMasks = savingsMasks.filter((x) => x.id !== id);
  return savingsMasks;
}
export function accountUsage(id: string): AccountUsage {
  const own = db.transactions.filter((t) => t.accountId === id);
  return {
    operations: own.length,
    transferLegs: own.filter((t) => t.transferGroup).length,
    imports: 0,
    plannedPayments: 0,
    shares: 0,
    checkpoints: 1,
    goalMoves: 0,
  };
}
/** Mock of DELETE /accounts/{id}: the same three ways to treat the operations as on the server. */
export function removeAccount(id: string, c?: AccountDeleteChoice): AccountDeleteResult {
  const own = db.transactions.filter((t) => t.accountId === id);
  if (own.length && !c) throw new Error("У счёта есть операции: выберите, что с ними сделать");
  if (c?.operations === "delete" && c.confirmCount !== own.length)
    throw new Error("Число операций не совпадает");
  if (c?.operations === "delete")
    db.transactions = db.transactions.filter((t) => t.accountId !== id);
  else
    own.forEach((t) => {
      t.accountId = c?.operations === "move" ? c.moveTo : null;
    });
  for (const g of db.goals) if (g.accountId === id) linkGoal(g, null); // the goal keeps the last balance
  const i = accounts.findIndex((a) => a.id === id);
  if (i >= 0) accounts.splice(i, 1);
  return {
    operations: own.length,
    mode: own.length ? c!.operations : "none",
    dissolvedTransfers: 0,
  };
}
export function attachOperations(accountId: string, ids?: string[]): { attached: number } {
  const rows = db.transactions.filter((t) => t.accountId === null && (!ids || ids.includes(t.id)));
  rows.forEach((t) => {
    t.accountId = accountId;
  });
  return { attached: rows.length };
}
export function createAccount(a: AccountIn): Account {
  const acc: Account = {
    id: "acc-" + Date.now(),
    bank: a.bank,
    name: a.name,
    kind: a.kind,
    currency: a.currency ?? "KZT",
    balance: a.balance ?? 0,
    confirmed: true,
    balanceKnown: a.balance != null,
    balanceAsOf: a.balance != null ? (a.balanceAsOf ?? AS_OF) : null,
    balanceSource: a.balance != null ? "manual" : null,
  };
  const r = acc.currency === "KZT" ? 1 : rates.rates.find((x) => x.currency === acc.currency)?.rate;
  if (r && acc.currency !== "KZT")
    Object.assign(acc, { rate: r, rateDate: AS_OF, rateStale: true });
  if (r && a.balance != null)
    Object.assign(acc, {
      balanceKzt: Math.round(a.balance * r),
      currentBalanceKzt: Math.round(a.balance * r),
    });
  accounts.push(acc);
  return acc;
}
const equityOf = (a: Omit<Asset, "equity">) => a.value - (a.encumbered ? (a.debt ?? 0) : 0);
export function addAsset(a: AssetIn): Asset {
  const n: Asset = {
    ...a,
    id: "as" + Date.now(),
    monthlyIncome: a.producesIncome ? (a.monthlyIncome ?? null) : null,
    debt: a.encumbered ? (a.debt ?? null) : null,
    equity: 0,
  };
  n.equity = equityOf(n);
  db.assets.push(n);
  return n;
}
export function updateAsset(id: string, p: Partial<AssetIn>): Asset {
  const a = db.assets.find((x) => x.id === id)!;
  Object.assign(a, p);
  if (!a.producesIncome) a.monthlyIncome = null;
  if (!a.encumbered) a.debt = null;
  a.equity = equityOf(a);
  return a;
}
export function capital(): Capital {
  const known = accounts.filter((a) => a.confirmed && a.balanceKnown);
  const acc = known.length
    ? known.reduce((x, a) => x + (a.currentBalanceKzt ?? a.balance), 0)
    : null;
  const assets = db.assets.reduce((x, a) => x + a.value, 0),
    liens = db.assets.reduce((x, a) => x + (a.encumbered ? (a.debt ?? 0) : 0), 0);
  return {
    asOf: AS_OF,
    accounts: acc,
    assets,
    liens,
    total: acc === null ? null : acc + assets - liens,
  };
}
export function bankReport(sections: ReportSection[]): BankReport {
  const c = capital();
  const inc = db.income.filter((i) => i.confirmed && !i.rejected),
    ob = db.obligations.filter((o) => o.confirmed && !o.rejected);
  const r: BankReport = {
    asOf: AS_OF,
    generatedOn: AS_OF,
    name: db.me.name,
    modelVersion: "demo",
    sections,
    dataThrough: null,
    currency: "KZT",
  };
  if (sections.includes("resilience")) r.resilience = null;
  if (sections.includes("income"))
    r.income = {
      items: inc.map((i) => ({
        name: i.name,
        kind: i.kind ?? "salary",
        amount: i.amount,
        amountMin: i.amountMin ?? null,
        amountMax: i.amountMax ?? null,
        dayOfMonth: i.dayOfMonth,
      })),
      monthly: inc.reduce((x, i) => x + i.amount, 0),
      monthlyLow: inc.reduce((x, i) => x + (i.amountMin ?? i.amount), 0),
    };
  if (sections.includes("obligations"))
    r.obligations = {
      items: ob.map((o) => ({
        name: o.name,
        kind: o.kind,
        amount: o.amount,
        debtLeft: o.debtLeft ?? null,
      })),
      monthly: ob.reduce((x, o) => x + o.amount, 0),
      debtLeft: ob.reduce((x, o) => x + (o.debtLeft ?? 0), 0),
    };
  if (sections.includes("capital"))
    r.capital = {
      accounts: accounts
        .filter((a) => a.confirmed && a.balanceKnown)
        .map((a) => ({
          bank: a.bank,
          name: a.name,
          kind: a.kind ?? null,
          balance: a.currentBalanceKzt ?? a.balance,
          asOf: a.balanceAsOf ?? null,
        })),
      assets: db.assets,
      accountsTotal: c.accounts,
      assetsTotal: c.assets,
      liens: c.liens,
      total: c.total,
    };
  return r;
}
export function addCheckpoint(
  id: string,
  cp: { balance: number; asOf: string; source?: "manual" | "statement" },
): Account {
  const acc = accounts.find((a) => a.id === id)!;
  return Object.assign(acc, {
    balance: cp.balance,
    balanceKnown: true,
    balanceAsOf: cp.asOf,
    balanceSource: cp.source ?? "manual",
    confirmed: true,
  });
}
const autoKind = (t: Transaction): TxKind =>
  t.internal ? "transfer_own" : t.amount > 0 ? "income" : "expense";
/** Mock of GET /transactions/totals: the operations of the same filter, by the server's rules. */
export function transactionTotals(f: TxQuery) {
  return mockTotals(
    filterTransactions(f),
    Object.fromEntries(rates.rates.map((r) => [r.currency, r.rate])),
  );
}

export function filterTransactions(f: TxQuery): Transaction[] {
  const bankOf = (id: string) => accounts.find((a) => a.id === id)?.bank;
  return db.transactions
    .filter(
      (t) =>
        (!f.from || t.date >= f.from) &&
        (!f.to || t.date <= f.to) &&
        (!f.account || t.accountId === f.account) &&
        (!f.bank || bankOf(t.accountId ?? "") === f.bank) &&
        (!f.unassigned || t.accountId === null) &&
        (!f.category || t.categoryId === f.category) &&
        (!f.q || t.merchant.toLowerCase().includes(f.q.toLowerCase())),
    )
    .map((t) => ({ ...t, kind: t.kind ?? autoKind(t), kindSource: t.kindSource ?? "auto" }));
}
export function setTxKind(id: string, kind: TxKind | null, saveRule: boolean): Transaction {
  const t = db.transactions.find((x) => x.id === id)!;
  const targets = saveRule ? db.transactions.filter((x) => x.merchant === t.merchant) : [t];
  for (const x of targets)
    Object.assign(
      x,
      kind
        ? { kind, kindSource: "user" }
        : { kind: autoKind({ ...x, kind: undefined }), kindSource: "auto" },
    );
  return t;
}
export function decide<R extends { id: string; confirmed: boolean; rejected?: boolean }>(
  rows: R[],
  id: string,
  d: Decision,
): R {
  const r = rows.find((x) => x.id === id)!;
  if (d.rejected) Object.assign(r, { rejected: true, confirmed: false });
  else if (d.confirmed) Object.assign(r, { confirmed: true, rejected: false });
  else {
    if (d.confirmed === false) r.confirmed = false;
    if (d.rejected === false) r.rejected = false;
  }
  return r;
}

export function monthKey(isoDate: string) {
  return isoDate.slice(0, 7);
}

export function summary(month: string): DashboardSummary {
  const [y, m] = month.split("-").map(Number);
  const prev = `${m === 1 ? y - 1 : y}-${String(m === 1 ? 12 : m - 1).padStart(2, "0")}`;
  const tx = db.transactions.filter((t) => !t.internal);
  const sum = (mk: string, f: (t: Transaction) => boolean) =>
    tx.filter((t) => monthKey(t.date) === mk && f(t)).reduce((s, t) => s + t.amount, 0);
  const income = sum(month, (t) => t.amount > 0);
  const expense = -sum(month, (t) => t.amount < 0);
  const prevExpense = -sum(prev, (t) => t.amount < 0);
  const topCategories = categories
    .filter((c) => c.id !== "income")
    .map((c) => ({
      categoryId: c.id,
      amount: -sum(month, (t) => t.categoryId === c.id && t.amount < 0),
      prev: -sum(prev, (t) => t.categoryId === c.id && t.amount < 0),
    }))
    .filter((c) => c.amount > 0 || c.prev > 0)
    .sort((a, b) => b.amount - a.amount);
  return { month, income, expense, net: income - expense, prevExpense, topCategories };
}

export function monthEnd(): MonthEndForecast {
  const s = summary(monthKey(AS_OF));
  const day = Number(AS_OF.slice(8));
  const pace = s.expense / day;
  const median = Math.round((s.expense + pace * (31 - day) * 0.92 + 220_000 * 0) / 1000) * 1000;
  return {
    as_of: AS_OF,
    model_version: MODEL_VERSION,
    month: monthKey(AS_OF),
    spentSoFar: s.expense,
    median,
    low: median - 60_000,
    high: median + 75_000,
    prevMonth: s.prevExpense,
    pacePerDay: Math.round(pace),
    drivers: [
      { label: "Кафе и доставка", delta: 38_000 },
      { label: "Покупки на Kaspi", delta: 24_000 },
      { label: "Транспорт", delta: -9_000 },
    ],
  };
}

function fan(
  start: number,
  days: number,
  drift: number,
  vol: number,
  extra: (i: number, date: string) => number = () => 0,
): BalancePoint[] {
  const out: BalancePoint[] = [];
  let mid = start;
  for (let i = 0; i <= days; i++) {
    const date = addDays(AS_OF, i);
    const dom = Number(date.slice(8));
    if (i > 0) {
      mid += drift;
      if (dom === 5) mid += 620_000;
      if (dom === 20) mid += 180_000;
      if (dom === 1) mid -= 220_000;
      if (dom === 10) mid -= 54_300;
      if (dom === 15) mid -= 87_500;
      if (dom === 12) mid -= 28_400;
      mid += extra(i, date);
    }
    const w = vol * Math.sqrt(i);
    const r = (v: number) => Math.round(v / 100) * 100;
    out.push({
      date,
      p10: r(mid - 1.28 * w),
      p25: r(mid - 0.67 * w),
      p50: r(mid),
      p75: r(mid + 0.67 * w),
      p90: r(mid + 1.28 * w),
    });
  }
  return out;
}

const START_BALANCE = accounts.reduce((s, a) => s + a.balance, 0);
/** Demo: there is no forecast engine in the browser, so every variant equals the forecast. */
export function compare(until: string, variants: number): Comparison {
  const days = Math.max(7, Math.min(180, daysBetween(AS_OF, until)));
  const b = balance(days);
  const low = b.days.reduce((a, p) => (p.p50 < a.p50 ? p : a), b.days[0]);
  const end = b.days[b.days.length - 1];
  const result = {
    firstNegative: null,
    minBalance: low.p50,
    minDate: low.date,
    endBalance: end.p50,
    pShortfall: 0,
    score: 60,
    runwayMonths: 1,
    dti: 0,
  };
  return {
    as_of: b.as_of,
    model_version: b.model_version,
    until,
    variants: Array.from({ length: variants }, () => ({ result, points: b.days, loans: [] })),
  };
}

export function balance(days: number): BalanceForecast {
  const pts = fan(START_BALANCE, days, -19_500, 26_000);
  const riskDays = pts
    .filter((p) => p.p10 < 50_000)
    .slice(0, 6)
    .map((p) => ({
      date: p.date,
      reason: p.date.endsWith("-01")
        ? "Аренда до зарплаты"
        : "Платежи по кредитам до поступления дохода",
      pBelowZero: Math.min(0.45, Math.max(0.04, (50_000 - p.p10) / 600_000)),
    }));
  const payments: BalanceForecast["payments"] = [];
  for (let i = 1; i <= days; i++) {
    const d = addDays(AS_OF, i);
    for (const o of db.obligations)
      if (Number(d.slice(8)) === o.dayOfMonth)
        payments.push({ date: d, name: o.name, amount: o.amount });
  }
  return { as_of: AS_OF, model_version: MODEL_VERSION, days: pts, riskDays, payments };
}

export function calendar(): ObligationsCalendar {
  const months = Array.from({ length: 12 }, (_, i) => {
    const d = new Date(Date.UTC(2026, 10 + i, 1));
    const mk = iso(d).slice(0, 7);
    const active = (o: Obligation) => !o.endsAt || mk <= o.endsAt;
    const by = (k: Obligation["kind"][]) =>
      db.obligations
        .filter((o) => k.includes(o.kind) && active(o))
        .reduce((s, o) => s + o.amount, 0);
    return {
      month: mk,
      credit: by(["credit"]),
      installment: by(["installment"]),
      regular: by([
        "rent",
        "utility",
        "subscription",
        "education",
        "savings",
        "alimony",
        "private",
      ]),
    };
  });
  return { months, income: 800_000 };
}
export function dtiHistory(): DtiPoint[] {
  if (db.dti) return db.dti;
  const vals = [0.12, 0.13, 0.13, 0.19, 0.2, 0.21, 0.25, 0.26, 0.24, 0.25, 0.27, 0.268];
  // the server's levels (services/dti): below 30 % ok, from 50 % risk
  return vals.map((dti, i) => ({
    month: iso(new Date(Date.UTC(2025, 10 + i, 1))).slice(0, 7),
    dti,
    status: "ok" as const,
    level: dti < 0.3 ? ("ok" as const) : dti < 0.5 ? ("warn" as const) : ("risk" as const),
    okBelow: 0.3,
    riskFrom: 0.5,
  }));
}

export function resilience(): Resilience {
  return {
    as_of: AS_OF,
    model_version: MODEL_VERSION,
    score: 62,
    pShortfall: 0.18,
    runwayMonths: 1.4,
    components: [
      {
        key: "buffer",
        name: "Финансовая подушка",
        status: "risk",
        value: "1,4 мес.",
        explain: "Сбережений хватит примерно на 1,4 месяца обязательных расходов без дохода.",
        action: "Откладывать 10% с каждой зарплаты до 3 месяцев запаса",
      },
      {
        key: "dti",
        name: "Долговая нагрузка (КДН)",
        status: "warn",
        value: "27%",
        explain:
          "Платежи по кредитам и рассрочкам забирают 27% дохода. Комфортно — до 30%, банки смотрят на 50%.",
        action: "Не брать новые рассрочки до закрытия iPhone в апреле",
      },
      {
        key: "volatility",
        name: "Стабильность расходов",
        status: "warn",
        value: "±14%",
        explain:
          "Расходы колеблются от месяца к месяцу сильнее, чем доход. Главный источник — доставка еды.",
        action: "Поставить лимит на «Кафе и доставку» 60 000 ₸",
      },
      {
        key: "income",
        name: "Стабильность дохода",
        status: "ok",
        value: "2 поступления",
        explain: "Зарплата и аванс приходят регулярно 5 и 20 числа последние 6 месяцев.",
        action: "Всё в порядке, ничего делать не нужно",
      },
      {
        key: "fx",
        name: "Валютный риск",
        status: "ok",
        value: "8% расходов",
        explain: "Лишь небольшая часть ваших трат напрямую зависит от курса доллара.",
        action: "Следить за покупками импортной техники",
      },
    ],
  };
}
export function resilienceHistory() {
  const vals = [70, 71, 69, 66, 64, 65, 61, 58, 60, 59, 61, 62];
  return vals.map((score, i) => ({
    month: iso(new Date(Date.UTC(2025, 10 + i, 1))).slice(0, 7),
    score,
  }));
}

export const presets: ScenarioPreset[] = [
  {
    id: "fx15",
    name: "Тенге −15%",
    description: "Импортные товары и техника дорожают",
    shocks: [{ type: "fx", value: 15 }],
  },
  {
    id: "inf15",
    name: "Инфляция 15%",
    description: "Цены на продукты и услуги растут быстрее",
    shocks: [{ type: "inflation", value: 15 }],
  },
  {
    id: "inc20",
    name: "Доход −20%",
    description: "Сокращение премии или часов",
    shocks: [{ type: "income", value: 20 }],
  },
  {
    id: "job3",
    name: "Потеря работы на 3 месяца",
    description: "Доход 0 на время поиска",
    shocks: [{ type: "jobloss", value: 3 }],
  },
];

export function runScenario(shocks: Shock[], days = 90): ScenarioResult {
  const base = fan(START_BALANCE, days, -19_500, 26_000);
  let extraDrift = 0;
  let incomeCut = 0;
  let jobDays = 0;
  let vol = 26_000;
  for (const s of shocks) {
    if (s.type === "fx") {
      extraDrift -= 600 * s.value * 0.4;
      vol *= 1 + s.value / 100;
    }
    if (s.type === "inflation") {
      extraDrift -= 600 * Math.max(0, s.value - 8);
      vol *= 1.05;
    }
    if (s.type === "income") incomeCut = s.value / 100;
    if (s.type === "jobloss") jobDays = s.value * 30;
  }
  const scenario = fan(START_BALANCE, days, -19_500 + extraDrift, vol, (i, date) => {
    const dom = Number(date.slice(8));
    const inc = dom === 5 ? 620_000 : dom === 20 ? 180_000 : 0;
    return -(i <= jobDays ? inc : inc * incomeCut);
  });
  const minB = Math.min(...base.map((p) => p.p50));
  const minS = Math.min(...scenario.map((p) => p.p50));
  const endB = base[base.length - 1].p50;
  const endS = scenario[scenario.length - 1].p50;
  const pB = base.filter((p) => p.p10 < 0).length / base.length;
  const pS = scenario.filter((p) => p.p10 < 0).length / scenario.length;
  const st = (v: number): "ok" | "warn" | "risk" => (v < 0 ? "risk" : v < 100_000 ? "warn" : "ok");
  const fmt = (n: number) =>
    (n < 0 ? "−" : "") +
    Math.round(Math.abs(n))
      .toString()
      .replace(/\B(?=(\d{3})+(?!\d))/g, " ") +
    " ₸";
  return {
    as_of: AS_OF,
    model_version: MODEL_VERSION,
    base,
    scenario,
    deltas: [
      {
        label: `Баланс через ${days} дней`,
        base: fmt(endB),
        scenario: fmt(endS),
        status: st(endS),
      },
      { label: "Минимальный баланс", base: fmt(minB), scenario: fmt(minS), status: st(minS) },
      {
        label: "Дней с риском разрыва",
        base: `${Math.round(pB * days)}`,
        scenario: `${Math.round(pS * days)}`,
        status: pS > 0.2 ? "risk" : pS > 0.05 ? "warn" : "ok",
      },
      {
        label: "Индекс устойчивости",
        base: "62",
        scenario: `${Math.max(8, Math.round(62 - (endB - endS) / 40_000))}`,
        status: endB - endS > 800_000 ? "risk" : endB - endS > 200_000 ? "warn" : "ok",
      },
    ],
  };
}

export function insights(): Insight[] {
  return (
    [
      {
        id: "in1",
        status: "risk",
        title: "Возможен минус около 1 ноября",
        why: "Аренда 220 000 ₸ списывается за 4 дня до зарплаты, а прогнозный остаток к этому дню — около 90 000 ₸.",
        action: "Посмотреть прогноз",
        to: "/forecast",
      },
      {
        id: "in2",
        status: "warn",
        title: "Доставка еды +38% к сентябрю",
        why: "14 заказов Glovo и Wolt за 19 дней — это 61 000 ₸, в сентябре было 44 000 ₸ за весь месяц.",
        action: "Открыть расходы",
        to: "/expenses",
      },
      {
        id: "in3",
        status: "warn",
        title: "Ваша личная инфляция выше официальной",
        why: "Цены на то, что покупаете именно вы, выросли на 11,4% против 8,7% в среднем по стране — из-за продуктов и аренды.",
        action: "Почему так",
        to: "/macro",
      },
      {
        id: "in4",
        status: "ok",
        title: "Рассрочка за iPhone закончится в апреле",
        why: "После этого КДН снизится с 27% до 20%, освободится 54 300 ₸ в месяц.",
        action: "К обязательствам",
        to: "/debts",
      },
    ] as Insight[]
  ).filter((i) => !db.dismissed.has(i.id));
}

export function macro(): MacroIndicator[] {
  return [
    {
      code: "usdkzt",
      name: "USD/KZT",
      value: "512,4 ₸",
      change: "+3,1% за месяц",
      trend: "up",
      why: "Техника, лекарства и часть продуктов импортные: при росте доллара ваши покупки на Kaspi дорожают через 1–3 месяца.",
      series: [478, 481, 486, 490, 488, 494, 497, 499, 503, 506, 509, 512],
    },
    {
      code: "brent",
      name: "Нефть Brent",
      value: "$78,2",
      change: "−2,4% за месяц",
      trend: "down",
      why: "Нефть — главный экспорт Казахстана. Её цена влияет на курс тенге и бюджет, а значит на зарплаты в госсекторе.",
      series: [84, 83, 85, 82, 80, 81, 79, 80, 82, 80, 79, 78],
    },
    {
      code: "cpi",
      name: "Инфляция, год к году",
      value: "8,7%",
      change: "−0,3 п.п.",
      trend: "down",
      why: "Средний рост цен. Ваша личная инфляция отличается — смотрите блок ниже.",
      series: [9.8, 9.6, 9.5, 9.4, 9.3, 9.2, 9.1, 9.0, 9.0, 8.9, 9.0, 8.7],
    },
    {
      code: "rate",
      name: "Базовая ставка НБРК",
      value: "14,25%",
      change: "без изменений",
      trend: "flat",
      why: "От неё зависят ставки по депозитам и новым кредитам. Сейчас депозит может защитить подушку от инфляции.",
      series: [15.25, 15.25, 15, 15, 14.75, 14.75, 14.5, 14.5, 14.25, 14.25, 14.25, 14.25],
    },
    {
      code: "food",
      name: "Продукты, год к году",
      value: "10,2%",
      change: "+0,4 п.п.",
      trend: "up",
      why: "Продукты — ваша крупнейшая категория (22% трат), поэтому этот рост вы почувствуете сильнее всего.",
      series: [8.9, 9.1, 9.3, 9.2, 9.4, 9.6, 9.7, 9.8, 9.9, 9.8, 9.8, 10.2],
    },
  ];
}
export function personalInflation(): PersonalInflation {
  const row = (category: string, categoryId: string, share: number, rate: number) => ({
    category,
    categoryId,
    share,
    rate,
    pp: Math.round(share * rate * 10) / 10,
  });
  return {
    as_of: AS_OF,
    model_version: MODEL_VERSION,
    personal: 0.091,
    official: 0.087,
    coverage: 0.72,
    uncategorizedMinor: 4_500_000,
    contributions: [
      row("Продукты", "food", 0.4, 10.2),
      row("Жильё и ЖКУ", "housing", 0.25, 9.6),
      row("Кафе и доставка", "cafe", 0.14, 8.4),
      row("Транспорт", "transport", 0.1, 7.9),
      row("Покупки", "shopping", 0.06, 6.5),
      row("Здоровье", "health", 0.03, 8.8),
      row("Подписки и сервисы", "subscriptions", 0.02, 8.4),
    ],
  };
}
export function cityPrices(city: string): CityPrice[] {
  // like the server: a city without price data gets an empty list
  const FACTORS: Record<string, number> = { Алматы: 1.06, Астана: 1.04, Шымкент: 1, Караганда: 1 };
  const k = FACTORS[city];
  if (k === undefined) return [];
  return [
    ["Хлеб пшеничный", "кг", 380, 0.07],
    ["Молоко 2,5%", "л", 520, 0.09],
    ["Говядина", "кг", 3950, 0.12],
    ["Яйца", "10 шт", 720, 0.15],
    ["Картофель", "кг", 260, -0.04],
    ["Рис", "кг", 640, 0.06],
    ["Бензин АИ-92", "л", 245, 0.11],
    ["Проезд в автобусе", "поездка", 150, 0.25],
  ].map(([item, unit, p, c]) => ({
    item: item as string,
    unit: unit as string,
    price: Math.round((p as number) * k),
    change: c as number,
  }));
}

/** Demo only (the working mode reads the server's projection): the demo has no history, so the pace is the plan. */
export function goalProjection(g: Goal): GoalProjection {
  const left = Math.max(0, g.target - g.saved);
  const months = g.monthly > 0 ? Math.ceil(left / g.monthly) : null;
  const etaMonth =
    left === 0
      ? "2026-10"
      : months == null || months > 600
        ? null
        : iso(new Date(Date.UTC(2026, 9 + months, 1))).slice(0, 7);
  const [dy, dm] = g.deadline.split("-").map(Number);
  const monthsLeft = Math.max(0, (dy - 2026) * 12 + (dm - 10));
  return {
    goalId: g.id,
    etaMonth,
    requiredMonthly: Math.ceil(left / Math.max(1, monthsLeft) / 1000) * 1000,
    onTrack: etaMonth != null && etaMonth <= g.deadline,
    pace: "planned",
    paceMonthly: g.monthly,
    actualMonthly: null,
    actualMonths: 0,
    plannedMonthly: g.monthly,
    monthsLeft,
    left,
    reached: left === 0,
  };
}

export function fakeImport(bank: string): ImportReport {
  return {
    id: "imp-" + Date.now(),
    status: "done",
    parsed: db.transactions.length,
    needsReview: db.transactions.filter((t) => t.needsReview).length,
    period: { from: addDays(AS_OF, -110), to: AS_OF },
    bank: bank || "Kaspi Bank",
  };
}

export function createTx(t: TransactionIn): Transaction {
  const tx: Transaction = {
    id: "m" + Date.now(),
    date: t.date,
    amount: t.amount,
    currency: "KZT",
    merchant: t.merchant,
    categoryId: t.category ?? "other",
    accountId: t.accountId,
    needsReview: false,
    kind: t.kind ?? (t.amount > 0 ? "income" : "expense"),
    kindSource: "user",
    source: "manual",
    note: t.note ?? null,
  };
  db.transactions.unshift(tx);
  return tx;
}
export function updateTx(id: string, p: TransactionPatch): Transaction {
  const t = db.transactions.find((x) => x.id === id)!;
  const { category, ...rest } = p;
  return Object.assign(t, rest, category ? { categoryId: category } : {});
}
const plannedStatus = (p: PlannedPayment): PlannedPayment => {
  p.left = Math.max(0, p.amount - p.paid);
  if (p.status !== "cancelled")
    p.status = p.left === 0 ? "paid" : p.paid > 0 ? "partial" : "planned";
  return p;
};
export function addPlanned(i: PlannedIn): PlannedPayment {
  const p: PlannedPayment = {
    ...i,
    categoryId: i.category ?? null,
    id: "p" + Date.now(),
    status: "planned",
    paid: 0,
    left: i.amount,
    settlements: [],
  };
  db.planned.push(p);
  return p;
}
export function updatePlanned(id: string, patch: PlannedPatch): PlannedPayment {
  const p = db.planned.find((x) => x.id === id)!;
  const { cancelled, category, ...rest } = patch;
  Object.assign(p, rest, category !== undefined ? { categoryId: category } : {});
  if (cancelled !== undefined) p.status = cancelled ? "cancelled" : "planned";
  return plannedStatus(p);
}
export function settlePlanned(id: string, s: SettleIn): PlannedPayment {
  const p = db.planned.find((x) => x.id === id)!;
  const amount = s.amount ?? p.left;
  p.paid += amount;
  p.settlements.push({
    transactionId: s.transactionId ?? "m" + Date.now(),
    amount,
    period: p.dueOn,
  });
  return plannedStatus(p);
}

export function createTransfer(tr: TransferIn): Transaction[] {
  const group = "tr-" + tr.requestId;
  const done = db.transactions.filter((t) => t.transferGroup === group);
  if (done.length) return done;
  const legs: Transaction[] = [
    {
      id: "m" + Date.now(),
      date: tr.date,
      amount: -tr.amount,
      currency: "KZT",
      merchant: "Перевод",
      categoryId: "transfers",
      accountId: tr.fromAccountId,
      counterAccountId: tr.toAccountId,
      needsReview: false,
      internal: true,
      kind: "transfer_own",
      kindSource: "user",
      source: "manual",
      transferGroup: group,
    },
    {
      id: "m" + (Date.now() + 1),
      date: tr.date,
      amount: tr.toAmount ?? tr.amount,
      currency: "KZT",
      merchant: "Перевод",
      categoryId: "transfers",
      accountId: tr.toAccountId,
      counterAccountId: tr.fromAccountId,
      needsReview: false,
      internal: true,
      kind: "transfer_own",
      kindSource: "user",
      source: "manual",
      transferGroup: group,
    },
  ];
  db.transactions.unshift(...legs);
  if (tr.goalId) setTxGoal(legs[1].id, tr.goalId);
  return legs;
}

/** Name the other account of an operation: link the matching operation there, or record it when asked. */
export function pairTransfer(p: TransferPairIn): Transaction[] {
  const t = db.transactions.find((x) => x.id === p.transactionId)!;
  const amount = -Math.sign(t.amount) * (p.amount ?? Math.abs(t.amount));
  let twin = db.transactions.find(
    (x) => x.accountId === p.accountId && !x.transferGroup && x.amount === amount,
  );
  if (!twin) {
    if (!p.createMissing)
      throw new Error(
        "На этом счёте нет подходящей операции. Если выписки по нему нет, отметьте «записать вручную».",
      );
    twin = {
      ...t,
      id: "m" + Date.now(),
      amount,
      accountId: p.accountId,
      merchant: "Перевод",
      source: "manual",
      categoryId: "transfers",
    };
    db.transactions.unshift(twin);
  }
  const group = "link-" + t.id;
  for (const [x, other] of [
    [t, twin],
    [twin, t],
  ])
    Object.assign(x, {
      transferGroup: group,
      counterAccountId: other.accountId,
      internal: true,
      kind: "transfer_own",
      kindSource: "user",
    });
  return [t, twin];
}

export function fakePreview(bank: string): ImportPreview {
  return {
    bank: bank || "Kaspi Bank",
    accountName: "Kaspi Gold",
    numberMask: null,
    currency: "KZT",
    periodFrom: "2026-09-01",
    periodTo: "2026-09-30",
    operations: 42,
    closingBalance: 120000,
    suggestedAccountId: accounts[0]?.id ?? null,
    matchedBy: "name",
    needsChoice: true,
    accounts: accounts.map((a) => ({
      id: a.id,
      bank: a.bank,
      name: a.name,
      currency: a.currency,
      numberMask: a.numberMask ?? null,
    })),
  };
}

export const ruleVariables = [
  { name: "days_in_month", description: "дней в месяце (28–31)" },
  { name: "income_min", description: "осторожный доход" },
];
/** Mock evaluation of the two common rules (the real parser is on the server). */
export function rulePreview(r: RuleIn): RulePreview {
  const days = 30;
  if (r.kind === "per_day") {
    const a = Number(r.params.perDay) * days;
    return {
      amount: a,
      explanation: `${r.params.perDay} ₸ × ${days} дн. = ${a} ₸`,
      estimate: false,
    };
  }
  if (r.kind === "percent_income")
    return {
      amount: null,
      explanation: "не рассчитано: нужен подтверждённый доход",
      missing: "income_min",
      estimate: true,
    };
  if (r.kind === "formula" && /[^\w\s+\-*/().,;×÷]/.test(r.expression ?? ""))
    return { error: "недопустимый символ", errorPos: 0 };
  return { amount: 0, explanation: r.expression ?? "", estimate: false };
}
export function setRule(type: string, id: string, r: RuleIn): RuleInfo {
  const p = rulePreview(r);
  const info: RuleInfo = {
    kind: r.kind,
    params: r.params,
    expression: r.expression ?? "",
    validFrom: AS_OF.slice(0, 7),
    amountThisMonth: p.amount ?? null,
    explanation: p.explanation ?? "",
    estimate: !!p.estimate,
    missing: p.missing ?? null,
    amountsByMonth: { [AS_OF.slice(0, 7)]: p.amount ?? null },
  };
  const row =
    type === "obligation"
      ? db.obligations.find((o) => o.id === id)
      : db.planned.find((x) => x.id === id);
  if (row) row.rule = info;
  return info;
}
/** Mock of the masks: the server also keeps links across months and resolves conflicts between payments. */
const matchRejected = new Set<string>();
const matching = (pattern: string) =>
  db.transactions.filter((t) => t.amount < 0 && !t.voided && matchesMask(pattern, t.merchant));
const matchPicked = new Map<string, string>(); // operation -> payment
const rowsOf = (o: Obligation) =>
  db.transactions.filter((t) =>
    matchPicked.has(t.id)
      ? matchPicked.get(t.id) === o.id
      : (o.matchRules ?? []).some((r) => matching(r.pattern).includes(t)),
  );
export function matchPreview(pattern: string, obligationId?: string): MatchPreview {
  if (maskTooShort(pattern))
    return { error: "В маске нужно минимум 3 буквы или цифры", total: 0, skipped: 0, items: [] };
  const rows = matching(pattern);
  return {
    total: rows.length,
    skipped: 0,
    items: rows.slice(0, 50).map((t) => ({
      transactionId: t.id,
      date: t.date,
      amount: t.amount,
      currency: t.currency,
      merchant: t.merchant,
      linkedTo:
        db.obligations.find((o) => o.id !== obligationId && rowsOf(o).includes(t))?.name ?? null,
    })),
  };
}
export function saveMatchRule(id: string, pattern: string, ruleId?: string): Obligation {
  const o = db.obligations.find((x) => x.id === id)!;
  const rule = {
    id: ruleId ?? "m" + Date.now(),
    pattern: pattern.trim(),
    operations: matching(pattern).length,
  };
  o.matchRules = ruleId
    ? (o.matchRules ?? []).map((r) => (r.id === ruleId ? rule : r))
    : [...(o.matchRules ?? []), rule];
  return o;
}
export function deleteMatchRule(id: string, ruleId: string): Obligation {
  const o = db.obligations.find((x) => x.id === id)!;
  o.matchRules = (o.matchRules ?? []).filter((r) => r.id !== ruleId);
  return o;
}
export function obligationPayments(id: string): ObligationPayment[] {
  const o = db.obligations.find((x) => x.id === id)!;
  return rowsOf(o).map((t) => ({
    transactionId: t.id,
    date: t.date,
    amount: t.amount,
    currency: t.currency,
    merchant: t.merchant,
    month: t.date.slice(0, 7),
    manual: matchPicked.get(t.id) === id,
    rejected: matchRejected.has(`${id}:${t.id}`),
  }));
}
/** Mock of manual paid marks and the history of payments: the server also counts linked operations. */
export function markPaid(id: string, month: string, paid: boolean): Obligation {
  const o = db.obligations.find((x) => x.id === id)!;
  const rest = (o.markedPaid ?? []).filter((x) => x !== month);
  o.markedPaid = paid ? [...rest, month].sort() : rest;
  const left = { ...o.leftByMonth };
  if (paid) left[month] = 0;
  else delete left[month];
  o.leftByMonth = left;
  return o;
}
export function paymentHistory(months: number): PaymentHistoryMonth[] {
  const [y, m] = AS_OF.split("-").map(Number);
  return Array.from({ length: months }, (_, k) => {
    const month = new Date(Date.UTC(y, m - 1 - k, 1)).toISOString().slice(0, 7);
    const items = db.obligations
      .filter((o) => o.confirmed && !o.rejected)
      .map((o) => {
        const date = `${month}-${String(Math.min(o.dayOfMonth, 28)).padStart(2, "0")}`;
        const marked = !!o.markedPaid?.includes(month);
        const status = marked
          ? ("marked" as const)
          : date >= AS_OF
            ? ("upcoming" as const)
            : ("unpaid" as const);
        return {
          obligationId: o.id,
          name: o.name,
          date,
          amount: o.amount,
          paid: 0,
          left: marked ? 0 : o.amount,
          status,
        };
      });
    return { month, coveredDays: 28, items };
  });
}
export function paymentCandidates(id: string, query: string, limit: number): LinkCandidates {
  const rows = db.transactions
    .filter((t) => t.amount < 0 && !t.voided && !t.internal && matchesMask(query, t.merchant))
    .sort((a, b) => b.date.localeCompare(a.date));
  return {
    total: rows.length,
    items: rows.slice(0, limit).map((t) => {
      const o = db.obligations.find(
        (x) => rowsOf(x).includes(t) && !matchRejected.has(`${x.id}:${t.id}`),
      );
      return {
        transactionId: t.id,
        date: t.date,
        amount: t.amount,
        currency: t.currency,
        merchant: t.merchant,
        linked: o?.id === id,
        linkedTo: o && o.id !== id ? o.name : null,
      };
    }),
  };
}
export function pickPayment(id: string, txId: string): Obligation {
  matchPicked.set(txId, id);
  matchRejected.delete(`${id}:${txId}`);
  return db.obligations.find((x) => x.id === id)!;
}
/** Mock of income links: an income operation picked as the arrival of a payout. */
export function receiptCandidates(id: string, query: string, limit: number): LinkCandidates {
  const rows = db.transactions
    .filter((t) => t.amount > 0 && !t.voided && !t.internal && matchesMask(query, t.merchant))
    .sort((a, b) => b.date.localeCompare(a.date));
  return {
    total: rows.length,
    items: rows.slice(0, limit).map((t) => {
      const i = db.income.find((x) => x.receipts?.some((r) => r.transactionId === t.id));
      return {
        transactionId: t.id,
        date: t.date,
        amount: t.amount,
        currency: t.currency,
        merchant: t.merchant,
        linked: i?.id === id,
        linkedTo: i && i.id !== id ? i.name : null,
      };
    }),
  };
}
export function pickReceipt(id: string, txId: string, period?: string): IncomeSource {
  const t = db.transactions.find((x) => x.id === txId)!;
  db.income.forEach((x) => {
    x.receipts = (x.receipts ?? []).filter((r) => r.transactionId !== txId);
  });
  const i = db.income.find((x) => x.id === id)!;
  i.receipts = [
    {
      transactionId: t.id,
      date: t.date,
      amount: t.amount,
      currency: t.currency,
      merchant: t.merchant,
      period: period ?? t.date,
    },
    ...(i.receipts ?? []),
  ];
  return i;
}
export function unlinkReceipt(id: string, txId: string): IncomeSource {
  const i = db.income.find((x) => x.id === id)!;
  i.receipts = (i.receipts ?? []).filter((r) => r.transactionId !== txId);
  return i;
}
export function decideMatch(id: string, txId: string, reject: boolean) {
  if (reject && matchPicked.get(txId) === id) {
    matchPicked.delete(txId);
    return { ok: true };
  }
  if (reject) matchRejected.add(`${id}:${txId}`);
  else matchRejected.delete(`${id}:${txId}`);
  return { ok: true };
}
export function deleteAmountRule(type: string, id: string) {
  const row =
    type === "obligation"
      ? db.obligations.find((o) => o.id === id)
      : db.planned.find((x) => x.id === id);
  if (row) row.rule = null;
  return { ok: true };
}

export const insightSettings: InsightSettings = {
  thresholds: [
    {
      key: "materialityMinor",
      label: "Минимальная заметная сумма, ₸",
      unit: "money",
      value: 5000,
      default: 5000,
      isDefault: true,
    },
  ],
  sensitive: [{ id: "K070", title: "Стоимость покупки в рабочих часах", enabled: false }],
  reminders: [{ id: "K210", title: "Шаг к цели", enabled: true }],
};
export function patchInsightSettings(p: {
  thresholds?: Record<string, number | null>;
  sensitive?: Record<string, boolean>;
  reminders?: Record<string, boolean>;
}): InsightSettings {
  for (const [k, v] of Object.entries(p.reminders ?? {})) {
    const x = insightSettings.reminders?.find((y) => y.id === k);
    if (x) x.enabled = v;
  }
  for (const [k, v] of Object.entries(p.thresholds ?? {})) {
    const t = insightSettings.thresholds.find((x) => x.key === k);
    if (t)
      Object.assign(
        t,
        v == null ? { value: t.default, isDefault: true } : { value: v, isDefault: false },
      );
  }
  for (const [k, v] of Object.entries(p.sensitive ?? {})) {
    const x = insightSettings.sensitive.find((y) => y.id === k);
    if (x) x.enabled = v;
  }
  return insightSettings;
}

export function addNeed(n: DailyNeedIn) {
  db.needs.push({
    ...n,
    id: "n" + Date.now(),
    coveredBy: n.coveredBy ?? null,
    skipped: false,
    perDay: 0,
    perMonth: 0,
  });
  return { ok: true };
}
/** Mock of GET /money-plan: the server computes it in real mode. */
export function moneyPlan(): MoneyPlan {
  const s = mockMoney({
    today: AS_OF,
    essentialExpenses: db.me.essentialExpenses,
    accounts,
    obligations: db.obligations,
    incomes: db.income,
    planned: db.planned,
    goals: db.goals,
  });
  const perDay = db.needs.reduce((a, n) => a + (n.period === "day" ? n.amount : n.amount / 31), 0);
  return {
    asOf: AS_OF,
    liquid: s.liquid,
    liquidForeign: 0,
    protected: 0,
    accounts: s.accounts,
    liquidAccounts: s.liquidAccounts,
    protectedItems: [],
    plan: s.sts && {
      days: s.sts.days,
      until: s.sts.until,
      horizon: s.sts.horizon === "income" ? "income" : "fixed",
      committed: s.sts.committed,
      needs: perDay * s.sts.days,
      safeDaily: Math.max(0, Math.floor(s.sts.safeDaily - perDay)),
      limitDaily: s.sts.safeDaily,
      freeDaily: Math.max(0, Math.floor(s.sts.safeDaily - perDay)),
      deficit: s.sts.deficit,
      payments: s.sts.payments.map((p) => ({ ...p, name: p.name ?? "" })),
      mode: s.sts.deficit > 0 ? "needs" : "normal",
      needsDaily: perDay,
      needsSource: db.needs.length ? "stated" : "minimum",
      deficitDate: null,
      runwayDays: null,
      paymentsCover: s.sts.deficit > 0 ? 0 : s.sts.committed,
      paymentOrder: s.sts.payments.map((p) => ({
        date: p.date,
        amount: p.amount,
        name: p.name ?? "",
        level: 5,
        covered: s.sts!.deficit <= 0,
      })),
      tags: [],
      message: null,
    },
    // the mock has no day-by-day run: it reports no expected money
    expected: s.sts && { deficit: s.sts.deficit, items: [] },
    needs: db.needs.map((n) => ({
      ...n,
      perDay: n.period === "day" ? n.amount : Math.round(n.amount / 31),
      perMonth: n.period === "day" ? n.amount * 31 : n.amount,
    })),
    needToday: db.needs.length ? perDay : null,
    suggestedDaily: 8_000,
    everyday: {
      perDay: 7_200,
      total: 115_200,
      days: 16,
      calendarDays: 19,
      from: AS_OF.slice(0, 8) + "01",
      to: AS_OF,
      lastOperation: "2026-10-16",
      foreign: 4_500,
      unconverted: 0,
    },
    everydayKnown: db.needs.length > 0,
    setAside: db.setAside ?? {
      amount: null,
      free: null,
      missing: ["needs", "income"],
      items: [],
      days: 35,
      hasTargets: true,
    },
    // fixed figures: the server computes the paces (services/spend_strategy.py); the mock only keeps their order
    strategies:
      s.sts &&
      mockStrategies(Math.max(0, Math.floor(s.sts.safeDaily)), s.sts.days, s.sts.until, perDay),
  };
}

let chosenStrategy: SpendStrategyId | null = null;
export function setSpendStrategy(id: SpendStrategyId | null) {
  chosenStrategy = id;
  return { ok: true as const };
}
function mockStrategies(max: number, days: number, until: string, needs: number): SpendStrategies {
  const normal = Math.min(7_200, max),
    save = Math.min(4_500, normal);
  const goal = (daily: number) => ({
    id: "g1",
    name: "Ноутбук",
    baseEta: "2027-06",
    eta: "2027-06",
    monthsEarlier: 0,
    extraMonthly: (max - daily) * 30,
  });
  return {
    chosen: chosenStrategy,
    days,
    until,
    historyDays: 75,
    windowDays: 90,
    enoughDays: 60,
    lowData: false,
    needsPerDay: needs || null,
    goalReserve: 0,
    items: [
      {
        id: "save",
        daily: save,
        source: "history",
        capped: save < 4_500,
        goal: { ...goal(save), eta: "2027-03", monthsEarlier: 3 },
      },
      {
        id: "normal",
        daily: normal,
        source: "history",
        capped: normal < 7_200,
        goal: { ...goal(normal), eta: "2027-05", monthsEarlier: 1 },
      },
      { id: "max", daily: max, source: "limit", capped: false, goal: goal(max) },
    ],
  };
}

/** Mock of GET /explain/{id}: only the limit, laid out from the mock money plan (the server traces every number). */
export function explain(id: string): import("./types").Explain {
  if (id !== "safe_daily")
    throw new Error("Трассировка этого числа доступна только при работе с сервером");
  const mp = moneyPlan(),
    p = mp.plan!;
  const line = (key: string, label: string, op: "plus" | "minus", amount: number) => ({
    key,
    label,
    op,
    unit: "money",
    amount,
    text: null,
    note: null,
    date: null,
    ref: null,
    items: [],
  });
  return {
    id,
    title: "Можно тратить в день",
    summary: "Сколько можно тратить каждый день до ближайшей выплаты.",
    unit: "money",
    currency: "KZT",
    value: p.safeDaily,
    subject: null,
    missing: [],
    how: [],
    asOf: mp.asOf,
    modelVersion: "mock",
    calcVersion: "explain-1",
    formula: "Свободные деньги минус платежи и нужды, поделённые на дни до выплаты.",
    sources: ["Остатки счетов", "Подтверждённые платежи"],
    inputs: [
      line("liquid", "Текущие счета и наличные", "plus", mp.liquid ?? 0),
      line("payments", "Подтверждённые платежи в горизонте", "minus", p.committed),
    ],
    steps: [],
    notes: [],
  };
}

/** Mock of GET /profile/basis (payments and needs only: the server has the full rules). */
export function planBasis(month = AS_OF.slice(0, 7)): PlanBasis {
  const days = new Date(Number(month.slice(0, 4)), Number(month.slice(5)), 0).getDate();
  const items: PlanBasis["essential"]["items"] = [
    ...db.obligations
      .filter((o) => o.confirmed && !o.rejected)
      .map((o) => ({
        type: "payment" as const,
        name: o.name,
        amount: o.amount,
        note: "в месяц",
        perDay: null,
        days: null,
      })),
    ...db.needs.map((n) => ({
      type: "need" as const,
      name: n.name,
      amount: n.period === "day" ? n.amount * days : n.amount,
      note: "в месяц",
      perDay: n.period === "day" ? n.amount : null,
      days: n.period === "day" ? days : null,
    })),
  ];
  const auto = items.length ? items.reduce((a, x) => a + x.amount, 0) : null;
  const full = db.needs.length > 0,
    manual = db.me.essentialExpenses ?? null;
  const inc = db.income.filter((i) => i.confirmed && !i.rejected);
  const sum = (f: (i: (typeof inc)[number]) => number) =>
    inc.length ? inc.reduce((a, i) => a + f(i), 0) : null;
  const mi = db.me.plannedIncome ?? null;
  return {
    month,
    days,
    asOf: AS_OF,
    essential: {
      value: manual ?? (full ? auto : null),
      auto,
      source:
        manual !== null
          ? full
            ? "manual"
            : "fallback"
          : full
            ? "auto"
            : auto !== null
              ? "partial"
              : "none",
      everydayKnown: full,
      manual,
      manualOn: manual !== null ? AS_OF : null,
      items,
    },
    income: {
      value: mi ?? sum((i) => i.amount),
      auto: sum((i) => i.amount),
      low: sum((i) => i.amountMin ?? i.amount),
      high: sum((i) => i.amountMax ?? i.amount),
      source: mi !== null ? (inc.length ? "manual" : "fallback") : inc.length ? "auto" : "none",
      manual: mi,
      manualOn: mi !== null ? AS_OF : null,
      items: inc.map((i) => ({ name: i.name, amount: i.amount, day: i.dayOfMonth })),
    },
  };
}

/** Mock of the amount changes: the amount shown is the one of the current month. */
export function setObligationAmount(id: string, month: string, amount: number | null): Obligation {
  const o = db.obligations.find((x) => x.id === id)!;
  o.baseAmount ??= o.amount;
  const rest = (o.amountHistory ?? []).filter((a) => a.from !== month);
  o.amountHistory = (amount === null ? rest : [...rest, { from: month, amount }]).sort((a, b) =>
    a.from.localeCompare(b.from),
  );
  o.amount = enteredAmount(o, todayIn().slice(0, 7));
  return o;
}

/** Mock of a goal linked to an account: saved = that account's balance in tenge, as on the server. */
function goalAccount(g: Goal): Account | undefined {
  return g.accountId ? accounts.find((a) => a.id === g.accountId) : undefined;
}
export function goalView(g: Goal): Goal & { projection: GoalProjection } {
  const a = goalAccount(g);
  if (!a) return { ...g, linked: false, accountId: null, projection: goalProjection(g) };
  const balance = a.currentBalanceKzt ?? a.balanceKzt ?? (a.currency === "KZT" ? a.balance : null);
  const v: Goal = {
    ...g,
    saved: balance ?? g.saved,
    linked: true,
    accountName: a.name,
    accountKind: a.kind ?? null,
    accountCurrency: a.currency,
    accountBalanceAsOf: balance == null ? null : (a.balanceAsOf ?? todayIn()),
    savedThisMonth: 0,
  };
  return { ...v, projection: goalProjection(v) };
}
function linkGoal(g: Goal, accountId: string | null) {
  if (accountId === (g.accountId ?? null)) return;
  if (g.accountId) g.saved = goalView(g).saved;
  if (accountId) {
    const a = accounts.find((x) => x.id === accountId);
    if (!a) throw new Error("Счёт не найден");
    const other = db.goals.find((x) => x.accountId === accountId && x.id !== g.id);
    if (other)
      throw new Error(
        `Счёт «${a.name}» уже связан с целью «${other.name}». Один счёт — одна цель.`,
      );
  }
  g.accountId = accountId;
}
/** PATCH /accounts/{id}: its own fields, and `goalId` for the account's side of the goal link. */
export function updateAccount(id: string, patch: Partial<Account> & { goalId?: string | null }) {
  const a = accounts.find((x) => x.id === id)!;
  const { goalId, ...fields } = patch;
  Object.assign(a, fields);
  if (goalId !== undefined) {
    for (const g of db.goals) if (g.accountId === id && g.id !== goalId) linkGoal(g, null);
    const chosen = db.goals.find((g) => g.id === goalId);
    if (chosen) linkGoal(chosen, id);
  }
  return a;
}
export function addGoal(input: Omit<Goal, "id">) {
  const g: Goal = { ...input, id: "g" + Date.now(), accountId: null };
  linkGoal(g, input.accountId ?? null);
  db.goals.push(g);
  return { ok: true };
}
export function updateGoal(id: string, p: GoalPatch) {
  const g = db.goals.find((x) => x.id === id)!;
  if ("accountId" in p) linkGoal(g, p.accountId ?? null);
  Object.assign(g, {
    name: p.name ?? g.name,
    target: p.target ?? g.target,
    monthly: p.monthly ?? g.monthly,
    deadline: p.deadline ?? g.deadline,
  });
  if ("why" in p) g.why = p.why?.trim() || null;
  return goalView(g);
}
function notLinked(g: Goal) {
  const a = goalAccount(g);
  if (a)
    throw new Error(
      `Цель считается по остатку счёта «${a.name}»: вкладывать вручную не нужно, пополните сам счёт.`,
    );
}

/** Mock of goal contributions: the saved amount follows them. */
export function addContribution(goalId: string, c: ContributionIn, tx?: Transaction): Goal {
  const g = db.goals.find((x) => x.id === goalId)!;
  notLinked(g);
  const legs = tx
    ? db.transactions.filter(
        (t) => t === tx || (!!tx.transferGroup && t.transferGroup === tx.transferGroup),
      )
    : [];
  g.contributions = [
    {
      id: "c" + Date.now() + (g.contributions?.length ?? 0),
      date: c.date,
      amount: c.amount,
      note: c.note,
      transactionId: tx?.id,
      fromAccountId: legs.find((t) => t.amount < 0)?.accountId,
      toAccountId: legs.find((t) => t.amount > 0)?.accountId,
    },
    ...(g.contributions ?? []),
  ];
  g.saved += c.amount;
  if (c.date.slice(0, 7) === todayIn().slice(0, 7))
    g.savedThisMonth = (g.savedThisMonth ?? 0) + c.amount;
  return g;
}
export function deleteContribution(goalId: string, id: string): Goal {
  const g = db.goals.find((x) => x.id === goalId)!;
  const c = g.contributions!.find((x) => x.id === id)!;
  g.contributions = g.contributions!.filter((x) => x !== c);
  g.saved -= c.amount;
  if (c.date.slice(0, 7) === todayIn().slice(0, 7))
    g.savedThisMonth = (g.savedThisMonth ?? 0) - c.amount;
  db.transactions
    .filter((t) => t.id === c.transactionId)
    .forEach((t) => Object.assign(t, { goalId: null, goalName: null }));
  return g;
}
export function setTxGoal(txId: string, goalId: string | null): Transaction {
  const t = db.transactions.find((x) => x.id === txId)!;
  const legs = db.transactions.filter(
    (x) => x === t || (!!t.transferGroup && x.transferGroup === t.transferGroup),
  );
  for (const g of db.goals)
    for (const c of g.contributions ?? [])
      if (legs.some((x) => x.id === c.transactionId)) deleteContribution(g.id, c.id);
  const goal = db.goals.find((g) => g.id === goalId);
  const side = legs.find((x) => x.amount > 0) ?? t;
  if (goal) addContribution(goal.id, { amount: Math.abs(side.amount), date: side.date }, side);
  legs.forEach((x) => Object.assign(x, { goalId: goal?.id ?? null, goalName: goal?.name ?? null }));
  return t;
}

// ---- stress, debts, property: the mock lays out a small deterministic picture; the server computes the real one
const MOCK_LIQ = {
  daysMin: 30,
  daysMax: 90,
  discountPctMin: 5,
  discountPctMax: 15,
  commissionPct: 1,
};
function assetRow(a: import("./types").Asset): import("./types").AssetRow {
  const lien = a.encumbered ? (a.debt ?? 0) : 0;
  const net = (d: number) => Math.max(0, Math.round(a.value * (1 - d / 100) * 0.99) - lien);
  return {
    id: a.id,
    kind: a.kind,
    name: a.name,
    value: a.value,
    valuedOn: a.valuedOn,
    income: a.producesIncome ? (a.monthlyIncome ?? null) : null,
    encumbrance: lien,
    typeLabel: a.kind,
    stale: false,
    ...MOCK_LIQ,
    priceLow: Math.round(a.value * 0.85),
    priceHigh: Math.round(a.value * 0.95),
    netLow: net(15),
    netHigh: net(5),
    net: net(10),
    arrivalMonth: 3,
  };
}
export function cushion(): import("./types").Cushion {
  const cash = accounts.reduce((s, a) => s + a.balance, 0),
    exp = db.me.essentialExpenses ?? null;
  const base = {
    asOf: AS_OF,
    source: "default",
    status: "temporary",
    targetMonths: 6,
    capMonths: 120,
    assets: db.assets.map(assetRow),
    cash,
    expenses: exp,
  };
  if (!exp)
    return {
      ...base,
      missing: ["expenses"],
      monthsCash: null,
      monthsWithAssets: null,
      margin: null,
      level: null,
    };
  const months = Math.round((cash / exp) * 10) / 10;
  return {
    ...base,
    missing: [],
    monthsCash: months,
    monthsWithAssets: months,
    margin: Math.round((months - 6) * 10) / 10,
    level: months >= 6 ? "ok" : months >= 3 ? "warn" : "risk",
  };
}
export function stressCatalog(): import("./types").StressCatalog {
  return {
    source: "default",
    status: "temporary",
    note: "Временные значения.",
    version: "mock",
    defaultsUsed: [],
    skipped: [],
    scenarios: [
      {
        id: "job_loss",
        title: "Потеря работы",
        description: "Доход пропадает полностью на несколько месяцев.",
        needsVerification: "",
        effects: ["Нет дохода: −100%, 6 мес."],
      },
      {
        id: "illness",
        title: "Болезнь",
        description: "Доход частично падает, нужны деньги на лечение.",
        needsVerification: "",
        effects: ["Лечение: 100 000–400 000 ₸, разово"],
      },
    ],
  };
}
export function stressRun(id: string): import("./types").StressRun {
  const c = cushion(),
    sc = stressCatalog().scenarios.find((s) => s.id === id) ?? stressCatalog().scenarios[0];
  const base = {
    id: sc.id,
    title: sc.title,
    description: sc.description,
    asOf: AS_OF,
    source: "default",
    status: "temporary",
    version: "mock",
    modelVersion: "mock",
    effects: sc.effects,
    needsVerification: "",
    horizonMonths: 12,
    draws: 0,
    notes: ["Это демонстрационный расчёт: настоящий считает сервер."],
  };
  if (c.missing.length) return { ...base, missing: c.missing };
  return {
    ...base,
    missing: [],
    cushionMonths: { base: c.monthsCash!, stress: Math.max(0, c.monthsCash! - 1) },
    runwayMonths: { base: null, stress: 5 },
    gapProbability: { base: 0, stress: 0.6 },
    limit: { base: 8_000, stress: 5_000 },
    level: "warn",
  };
}
// The catalogue of scenarios in the mock: a few records that cover the cases of the screen (the real list is served by the backend)
const SC = (
  no: number,
  title: string,
  kind: import("./types").ScenarioKind,
  over: Partial<import("./types").ScenarioItem> = {},
): import("./types").ScenarioItem => ({
  id: `cat-${String(no).padStart(3, "0")}`,
  no,
  title,
  kind,
  categoryNo: 1,
  requires: [],
  conditions: "Условие",
  impact: [{ area: "income", dir: "up" }],
  impactText: "Доход ↑",
  prevalence: "common",
  prevalenceText: "Распространённый",
  needsSpecialist: false,
  specialist: [],
  investment: false,
  overlaps: [],
  hasCalc: false,
  ...over,
});
const SC_LIST = [
  SC(1, "Повышение заработной платы", "opportunity", {
    requires: ["job"],
    hasCalc: true,
    overlaps: ["cat-002"],
  }),
  SC(2, "Повышение в должности", "opportunity", { requires: ["job"], overlaps: ["cat-001"] }),
  SC(18, "Увольнение или сокращение", "shock", {
    requires: ["job"],
    hasCalc: true,
    impact: [{ area: "income", dir: "down" }],
  }),
  SC(101, "Подработка в такси", "opportunity", {
    categoryNo: 5,
    requires: ["car"],
    conditions: "Автомобиль, водительские права",
    impact: [
      { area: "income", dir: "up" },
      { area: "expense", dir: "up" },
    ],
  }),
  SC(58, "Юридические консультации", "opportunity", {
    categoryNo: 3,
    requires: ["prof_skills"],
    needsSpecialist: true,
    specialist: ["legal", "tax"],
  }),
  SC(334, "Покупка акций", "decision", {
    categoryNo: 17,
    requires: ["savings"],
    needsSpecialist: true,
    specialist: ["financial"],
    investment: true,
    prevalence: "common",
    impact: [{ area: "assets", dir: "both" }],
  }),
  SC(495, "Ускорение инфляции", "macro", {
    categoryNo: 28,
    impact: [{ area: "expense", dir: "up" }],
    prevalence: "mass",
  }),
];
export function scenarioCatalog(): import("./types").ScenarioCatalog {
  return {
    version: 1,
    prevalenceNote: "Распространённость — экспертная оценка, не вероятность.",
    categories: [
      { no: 1, title: "Основная работа и заработная плата", note: "" },
      { no: 3, title: "Фриланс и профессиональные навыки", note: "" },
      { no: 5, title: "Автомобиль", note: "Автомобиль — актив и источник расходов." },
      {
        no: 17,
        title: "Накопления, депозиты и финансовые активы",
        note: "Это варианты для моделирования.",
      },
      { no: 28, title: "Макроэкономические события", note: "" },
    ],
    tags: [
      { id: "job", label: "Есть работа", auto: true },
      { id: "car", label: "Автомобиль", auto: true },
      { id: "prof_skills", label: "Профессиональные навыки", auto: false },
      { id: "savings", label: "Свободные деньги или накопления", auto: true },
    ],
    scenarios: SC_LIST,
  };
}
export function scenarioProfile() {
  return { autoTags: [{ tag: "job", reason: "есть подтверждённый доход «зарплата»" }] };
}
const SC_PARAMS: Record<string, import("./types").ScenarioDetail["calc"]> = {
  "cat-001": {
    params: [
      {
        key: "raise",
        label: "Прибавка к зарплате, ₸ в месяц",
        unit: "kzt",
        min: 0,
        max: 1e9,
        required: true,
        hint: null,
      },
      {
        key: "delay",
        label: "Через сколько месяцев начнётся",
        unit: "months",
        min: 0,
        max: 60,
        required: false,
        hint: "Пусто: с этого месяца",
      },
    ],
    assumptions: ["Прибавка идёт до конца расчёта."],
  },
  "cat-018": {
    params: [
      {
        key: "months",
        label: "Сколько месяцев без работы",
        unit: "months",
        min: 1,
        max: 60,
        required: true,
        hint: null,
      },
    ],
    assumptions: ["Весь доход пропадает на срок."],
  },
};
export function scenarioDetail(id: string): import("./types").ScenarioDetail {
  const s = SC_LIST.find((x) => x.id === id);
  if (!s) throw new Error("Такого сценария нет");
  return { ...s, calc: SC_PARAMS[id] ?? null };
}
export function scenarioRun(
  id: string,
  params: Record<string, number>,
): import("./types").ScenarioRun {
  const d = scenarioDetail(id);
  if (!d.calc) throw new Error("Для этого сценария расчёта нет");
  for (const p of d.calc.params)
    if (p.required && params[p.key] === undefined) throw new Error(`Заполните поле «${p.label}»`);
  return {
    ...stressRun("job_loss"),
    id,
    title: d.title,
    effects: [`Эффект: ${JSON.stringify(params)}`],
    params,
    assumptions: d.calc.assumptions,
    kind: d.kind,
    needsSpecialist: d.needsSpecialist,
    specialist: d.specialist,
    investment: d.investment,
  };
}
export function scenarioCompare(
  items: { id: string; params: Record<string, number> }[],
): import("./types").ScenarioCompare {
  if (items.length < 2) throw new Error("Для сравнения нужно хотя бы два сценария");
  const base = stressRun("job_loss");
  const runs = items.map((i) => scenarioRun(i.id, i.params));
  return {
    ...base,
    id: "combo",
    title: runs.map((r) => r.title).join(" + "),
    items: runs.map((r) => ({
      id: r.id,
      title: r.title,
      params: r.params,
      effects: r.effects,
      cushionMonths: r.cushionMonths,
      runwayMonths: r.runwayMonths,
      gapProbability: r.gapProbability,
      limit: r.limit,
      level: r.level,
      missing: r.missing,
    })),
    scenarios: runs.map((r) => ({
      id: r.id,
      title: r.title,
      assumptions: r.assumptions,
      needsSpecialist: r.needsSpecialist,
      specialist: r.specialist,
      investment: r.investment,
    })),
  };
}
export function debtPlan(extra: number): import("./types").DebtPlan {
  const debts = db.obligations.filter(
    (o) => o.confirmed && (o.kind === "credit" || o.kind === "installment") && o.debtLeft != null,
  );
  const rows = debts.map((o) => ({
    id: o.id,
    name: o.name,
    balance: o.debtLeft!,
    payment: o.amount,
    rate: o.interestRate ?? null,
    rateKnown: o.interestRate != null,
    estimated: false,
  }));
  const total = rows.reduce((s, d) => s + d.balance, 0),
    pay = rows.reduce((s, d) => s + d.payment, 0) + extra;
  const months = pay ? Math.ceil(total / pay) : null;
  const plan = (strategy: import("./types").DebtStrategy) => ({
    strategy,
    months,
    debtFreeDate: null,
    interest: 0,
    paid: total,
    never: [],
    debts: rows.map((d) => ({
      id: d.id,
      name: d.name,
      closedMonth: months,
      closedDate: null,
      interest: 0,
      paid: d.balance,
      freedMonthly: d.payment,
      limitGainDaily: Math.floor(d.payment / 30),
      cushionMonthsAfter: null,
    })),
  });
  return {
    asOf: AS_OF,
    modelVersion: "mock",
    extra,
    skipped: [],
    debts: rows,
    plans: rows.length
      ? { minimum: plan("minimum"), avalanche: plan("avalanche"), snowball: plan("snowball") }
      : {},
    notes: [],
    limitChangeNow: extra ? -Math.floor(extra / 30) : 0,
  };
}
export function assetOptions(): import("./types").AssetOptions {
  const c = cushion();
  return {
    asOf: AS_OF,
    source: "default",
    status: "temporary",
    missing: c.missing,
    cushionMonthsNow: c.monthsCash,
    capMonths: 120,
    notes: [],
    assets: db.assets.map((a) => ({
      ...assetRow(a),
      variants: [
        {
          id: "sell" as const,
          title: "Продать",
          assumptions: ["Срок и скидка — временные значения."],
          check: ["Проверить цену по объявлениям."],
          oneOff: { low: assetRow(a).netLow, high: assetRow(a).netHigh },
          monthly: null,
          cushionMonthsAfter: null,
        },
      ],
    })),
  };
}

// «Мой путь» in the mock: the same five stations and rewards as the server (backend/app/services/path.py), two conditions
const PATH_STATIONS = [
  {
    id: "accounts",
    label: "Счета",
    skill: "Учёт денег",
    xp: 15,
    hint: "Добавьте и подтвердите счёт, у которого известен остаток.",
  },
  {
    id: "plan",
    label: "Первый план",
    skill: "Планирование",
    xp: 25,
    hint: "Подтвердите доход и добавьте хотя бы один обязательный платёж.",
  },
  {
    id: "week",
    label: "Сверка недели",
    skill: "Точные остатки",
    xp: 25,
    hint: "Обновите остаток на каждом счёте после первого ввода: сверка не старше 7 дней.",
  },
  {
    id: "reserve",
    label: "Резерв",
    skill: "Финансовый резерв",
    xp: 30,
    hint: "Накопите денег хотя бы на месяц обязательных расходов.",
  },
  {
    id: "month",
    label: "Итог месяца",
    skill: "Разбор месяца",
    xp: 30,
    hint: "Проверьте категории операций за прошлый месяц: операции не меньше чем в 10 днях.",
  },
];
const pathAwards = new Map<string, number>();
let pathHidden = false;
/** The mock knows one daily action: the visit. */
let pathVisited = false;
export function pathState(): import("./types").PathState {
  const todayXp = pathVisited ? 1 : 0;
  const total = [...pathAwards.values()].reduce((a, b) => a + b, 0) + todayXp;
  const current = PATH_STATIONS.find((s) => !pathAwards.has(s.id))?.id ?? null;
  return {
    xp: total,
    level: 1 + Math.floor(total / 50),
    levelXp: total % 50,
    levelSize: 50,
    current,
    companionHidden: pathHidden,
    model: "path-1",
    today: [
      { id: "visit", label: "Заглянули", xp: 1, done: pathVisited },
      { id: "ops", label: "Внесли трату или выписку", xp: 3, done: false },
    ],
    todayXp,
    capXp: 10,
    yesterday: [],
    stations: PATH_STATIONS.map((s) => ({
      ...s,
      status: pathAwards.has(s.id) ? "done" : s.id === current ? "current" : "ahead",
      doneOn: pathAwards.has(s.id) ? AS_OF : null,
    })),
  };
}
export function pathSync(): import("./types").PathSync {
  const level = pathState().level,
    fresh: { id: string; label: string; xp: number }[] = [];
  const met: Record<string, boolean> = {
    accounts: accounts.some((a) => a.confirmed),
    reserve: (cushion().monthsCash ?? 0) >= 1,
  };
  for (const s of PATH_STATIONS)
    if (met[s.id] && !pathAwards.has(s.id)) {
      pathAwards.set(s.id, s.xp);
      fresh.push({ id: s.id, label: s.label, xp: s.xp });
    }
  const now = pathState();
  return { ...now, new: fresh, newActions: [], levelUp: fresh.length > 0 && now.level > level };
}
export function pathVisit(): import("./types").PathSync {
  const fresh = pathVisited ? [] : [{ id: "visit", label: "Заглянули", xp: 1 }];
  pathVisited = true;
  return { ...pathSync(), newActions: fresh };
}
export function pathHide(hidden: boolean): import("./types").PathState {
  pathHidden = hidden;
  return pathState();
}
export function pathReset() {
  pathAwards.clear();
  pathHidden = false;
  pathVisited = false;
}

export function decisionTree(
  req: import("./types").DecisionTreeRequest,
): import("./types").DecisionTree {
  return {
    asOf: AS_OF,
    shock: { id: req.shockId, title: "" },
    missing: ["cash"],
    horizonMonths: 12,
    cash: null,
    moves: [],
    waiting: [],
    tree: null,
    best: [],
    selected: null,
    assumptions: [],
  };
}
