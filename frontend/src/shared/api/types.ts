// Types of /api/v1. Amounts are in tenge (major units). `S[...]` is generated from docs/api/openapi-v1.json
// (npm run api:types). What is written out here is narrower than the contract (exact values where the server says
// "string") and contract.ts checks that it still fits, or exists only in the interface.
import type { CalcLogTree } from "@/shared/lib/calc-log";
import type { components } from "@/shared/api/v1/types";

type S = components["schemas"];

export type Status = "ok" | "warn" | "risk";

export interface User {
  id: string;
  email: string;
  name: string;
  city: string;
  currency: "KZT";
  /** IANA zone, Asia/Almaty by default. Plan fields: null = not provided yet (never read as 0). */
  timezone?: string;
  tourDone?: boolean;
  pinnedToday?: string | null;
  plannedIncome?: number | null;
  essentialExpenses?: number | null;
  workHours?: number | null;
  /** People the user supports; the limit reads it while there is no spending history. */
  dependents?: number | null;
  /** admin | operator | user | observer; consentAt = when the consent to data processing was given. */
  role?: "admin" | "operator" | "user" | "observer";
  consentAt?: string | null;
  consentVersion?: string | null;
  /** An administrator created from the environment: asked to change the password after the first sign-in. */
  mustChangePassword?: boolean;
  /** Contact phone, interface language and a small avatar (data URL; null = initials). */
  phone?: string | null;
  language?: "ru" | "kk" | "en";
  avatar?: string | null;
  /** The address was proved by a letter. */
  emailVerified?: boolean;
  /** the person's category choices help others as anonymous hints */ shareCategoryVotes?: boolean;
  /** forecast: payments (not loans) and incomes grow by official inflation; off by default */
  indexPayments?: boolean;
  indexIncome?: boolean;
}
export type Identities = S["IdentitiesOut"];
export type ProfilePatch = S["ProfilePatch"];
export type ResearchStatus = S["ResearchStatusOut"];
export type ResearchRow = S["ResearchRowOut"];
export type McpTokens = S["McpTokensOut"];
export type McpToken = S["McpTokenOut"];
export type McpTokenCreated = S["McpTokenCreatedOut"];
export type McpCalls = S["McpCallsOut"];
export type DataFileCounts = S["DataFileOut"];
export type Passkeys = S["PasskeysOut"];
export type Passkey = S["PasskeyOut"];
export type PasskeyOptions = S["OptionsOut"];
export type TelegramStatus = S["TelegramStatusOut"];
export type TelegramLink = S["TelegramLinkOut"];
export type TelegramTopics = S["TelegramTopicsIn"];
/** One place where the person is signed in; `current` is this browser. */
export interface AuthSessionInfo {
  id: string;
  device: string | null;
  createdAt: string;
  expiresAt: string;
  current: boolean;
}
export type AccountKind = "current" | "savings" | "deposit" | "cash";
export type AccountCurrency = "KZT" | "USD" | "EUR" | "RUB";
export type Rate = S["RateOut"];
export interface Rates {
  base: "KZT";
  source: string;
  rates: Rate[];
}
export type Account = S["AccountOut"];
export type Availability = Partial<
  Pick<Account, "frozenUntil" | "interestRate" | "earlyWithdrawal" | "creditLimit">
> & { frozenAmount?: number | null };
export type SavingsMask = S["SavingsMaskOut"];
export interface AccountIn extends Availability {
  bank: string;
  name: string;
  kind: AccountKind;
  currency?: AccountCurrency;
  balance?: number | null;
  balanceAsOf?: string | null;
}
export type TransferPairIn = S["TransferPairIn"];
export type TransferIn = S["TransferIn"];
export type TransferCandidate = S["TransferCandidate"];
export type ManualDuplicate = S["ManualDuplicate"];
export type TxKind =
  | "expense"
  | "income"
  | "income_salary"
  | "income_other"
  | "income_interest"
  | "transfer_own"
  | "transfer_third_party";

export type Category = S["CategoryOut"];
/** `essential: null` brings the default back. */
export interface CategoryPatch {
  name?: string | null;
  hidden?: boolean;
  essential?: boolean | null;
}
/** What most people choose for this merchant (shared registry, SoT-016). A suggestion: it changes nothing until accepted. */
export type CategoryHint = S["CategoryHintOut"];
export interface Transaction {
  goalId?: string | null;
  goalName?: string | null;
  /** review queue only: the hint of the shared registry; the server decides when there is one */ hint?: CategoryHint | null;
  id: string;
  date: string;
  amount: number;
  currency: string;
  merchant: string;
  categoryId: string;
  /** null = an operation without an account: its account was deleted and the history was kept */ accountId:
    string | null;
  needsReview: boolean;
  /** why it is in the review queue */ reviewReason?: "unknown" | "ambiguous" | null;
  /** ambiguous: the categories that fit, the suggested one first */ reviewCandidates?: string[];
  internal?: boolean;
  /** Effective type: the user's decision when kindSource = "user", otherwise derived from the import. */
  kind?: TxKind;
  kindSource?: "user" | "auto";
  source?: "import" | "manual";
  note?: string | null;
  voided?: boolean;
  /** a one-off expense by the user's word: not a habit */ unplanned?: boolean;
  transferGroup?: string | null;
  counterAccountId?: string | null;
  obligationId?: string | null;
  obligationName?: string | null;
  /** Imported values when the user corrected amount or date (the original is never overwritten). */
  original?: { amount: number; date: string } | null;
}
export type TransactionIn = S["TransactionIn"];
export type TransactionPatch = Partial<
  Pick<TransactionIn, "accountId" | "date" | "amount" | "merchant" | "note" | "unplanned">
> & { category?: string };
export interface TransactionEdit {
  action: "create" | "update" | "void" | "restore" | "delete";
  before?: Record<string, unknown> | null;
  after?: Record<string, unknown> | null;
  at: string;
}
export interface PlannedPayment {
  id: string;
  name: string;
  direction: "expense" | "income";
  amount: number;
  currency?: Currency;
  rate?: number;
  dueOn: string;
  dueTo?: string | null;
  repeat: "once" | "yearly";
  categoryId?: string | null;
  accountId?: string | null;
  mandatory: boolean;
  movable: boolean;
  status: "planned" | "partial" | "paid" | "cancelled";
  paid: number;
  left: number;
  settlements: { transactionId: string; amount: number; period: string }[];
  /** The entered amount when a rule computes `amount`. */
  baseAmount?: number | null;
  rule?: RuleInfo | null;
  /** The account that holds money set aside for this payment, and how much (null = the whole payment), in tenge. */
  reservedAccountId?: string | null;
  reserved?: number | null;
  /** An income: the part that comes for sure (0 = nothing is promised). */
  minimum?: number | null;
}
export type PlannedIn = Pick<
  PlannedPayment,
  "name" | "direction" | "amount" | "dueOn" | "repeat"
> & {
  mandatory?: boolean;
  movable?: boolean;
  minimum?: number | null;
  currency?: Currency;
  dueTo?: string | null;
  category?: string | null;
  accountId?: string | null;
  reservedAccountId?: string | null;
  reserved?: number | null;
};
export type PlannedPatch = Partial<PlannedIn> & { cancelled?: boolean };
export interface SettleIn {
  transactionId?: string;
  amount?: number;
  accountId?: string;
  date?: string;
}
export interface TxQuery {
  from?: string;
  to?: string;
  account?: string;
  bank?: string;
  q?: string;
  unassigned?: boolean;
  category?: string;
  /** with `category` only; "none" = operations whose subcategory is not known */ subcategory?: string;
}
/** What is tied to an account: shown before it is deleted. */
export type AccountUsage = S["AccountUsageOut"];
/** What to do with the operations of a deleted account: keep them without an account, move them, or delete them (the number is confirmed). */
export type AccountDeleteChoice =
  | { operations: "detach" }
  | { operations: "move"; moveTo: string }
  | { operations: "delete"; confirmCount: number };
/** One uploaded statement (GET /imports): «Загруженные выписки» in Operations. */
export interface ImportItem {
  id: string;
  bank: string;
  source: string;
  accountId: string | null;
  accountName: string | null;
  periodFrom: string | null;
  periodTo: string | null;
  /** operations it added */ parsed: number;
  duplicates: number;
  createdAt: string;
}
/** What undoing an import removes (GET /imports/{id}/undo, DELETE /imports/{id}). */
export type ImportUndo = S["ImportUndoOut"];
export interface AccountDeleteResult {
  operations: number;
  mode: "none" | "detach" | "move" | "delete";
  dissolvedTransfers: number;
}

export interface ImportReport {
  id: string;
  status: "processing" | "done" | "failed";
  parsed: number;
  needsReview: number;
  period: { from: string; to: string };
  bank: string;
  warnings?: string[];
  /** rows that could not be imported (named in warnings) */ skipped?: number;
  /** rows loaded before */ duplicates?: number;
  accountId?: string | null;
  accountName?: string | null;
  /** information from the statement that is not a problem (interest accrued for the year) */ notes?: string[];
  /** a deposit that expects a top-up every month: a goal to tie to it and the top-up as a payment of the plan */
  goalProposal?: GoalProposal | null;
  topupPayment?: TopupPayment | null;
  /** operations waiting for review that have a hint from other people */ hinted?: number;
  /** payments of this statement that fit several loans alike: the person says whose each is */
  loanQuestions?: LoanQuestion[];
}
export type LoanQuestion = S["LoanQuestionOut"];
/** A statement read on the device, as POST /imports/parsed takes it. */
export type ParsedStatementBody = S["ParsedStatementIn"];
/** Tie a goal to the deposit: link `goalId` (a housing goal without an account) or create a goal `name`. */
export type GoalProposal = S["GoalProposalOut"];
/** The monthly top-up found in the deposit's statement, waiting for the user's decision; `estimated`: check the amount. */
export type TopupPayment = S["TopupPaymentOut"];
export interface ImportPreview {
  bank: string;
  accountName: string;
  numberMask?: string | null;
  currency: string;
  periodFrom?: string | null;
  periodTo?: string | null;
  operations: number;
  openingBalance?: number | null;
  closingBalance?: number | null;
  suggestedAccountId?: string | null;
  matchedBy?: "number" | "name" | "saved" | null;
  /** true: the account could not be identified by its number — the user picks one or "new". */
  needsChoice: boolean;
  accounts: {
    id: string;
    bank: string;
    name: string;
    currency: string;
    numberMask?: string | null;
  }[];
  warnings?: string[];
  /** A debt certificate instead of a statement: compared with the loans and saved by POST /loans/certificate. */
  certificate?: Certificate | null;
}

export interface CertificateContract {
  key: string;
  title: string;
  mask?: string | null;
  signedOn?: string | null;
  limit?: number | null;
  overdue?: number | null;
  debt: number;
  closed: boolean;
  closedOn?: string | null;
  loanId?: string | null;
  matchedBy?: "contract" | "limit" | "debt" | null;
}
export interface Certificate {
  issuedOn: string;
  contracts: CertificateContract[];
  loans: {
    id: string;
    name: string;
    payment: number;
    dayOfMonth: number;
    debtLeft?: number | null;
    debtTypedOn?: string | null;
  }[];
  /** loans an earlier certificate named that this one does not list: closed? the person says */
  missing?: Certificate["loans"];
}
export interface CertificateItem {
  key: string;
  action: "update" | "create";
  loanId?: string;
  name?: string;
  kind?: "credit" | "installment";
  payment?: number;
  dayOfMonth?: number;
  debt: number;
  overdue?: number | null;
  closedOn?: string | null;
}

export interface Forecasted {
  as_of: string;
  model_version: string;
}

export type MonthEndForecast = S["MonthEndForecastOut"];
export type BalancePoint = S["BalancePointOut"];
/** Which official facts the forecast took and why one was left out (backend services/macro_feed.py). */
export interface MacroUse {
  enabled: boolean;
  cpiUsed: boolean;
  fxUsed: boolean;
  cpiMonth?: string | null;
  cpiPublished?: string | null;
  cpi?: number | null;
  fxDate?: string | null;
  fx?: number | null;
  indexRate?: number | null;
  reasons: string[];
}
export interface BalanceForecast extends Forecasted {
  /** null when neither the macro switch nor indexation is on */
  macro?: MacroUse | null;
  days: BalancePoint[];
  riskDays: { date: string; reason: string; pBelowZero: number }[];
  /** `confirmed: false`: found in the statements, not confirmed yet; the forecast still counts it. */
  payments: { date: string; name: string; amount: number; confirmed?: boolean }[];
  /** "stated": `days` spends the user's everyday needs, and `history` is the same forecast at the recent pace. */
  spendBasis?: "stated" | "history";
  dailySpend?: number;
  history?: BalancePoint[] | null;
  historyDaily?: number | null;
  /** Loan and housing payments a month that the statement shows but the obligations do not; `days` counts them. */
  uncoveredMonthly?: number;
  /** How the spending method did on the backtest (held-out synthetic lives, not this user's data); null for "stated". */
  quality?: ForecastQuality | null;
  /** Days of operations the everyday spending comes from; shortHistory: under 30 of them, a rough forecast. */
  historyDays?: number;
  shortHistory?: boolean;
  /** ADR-0003: false under `needDays` of history; every percentile is then the median and there are no risk days. */
  probabilistic?: boolean;
  needDays?: number;
  /** Risk days at the pace of the last months (when `history` is there). */
  historyRiskDays?: { date: string; reason: string; pBelowZero: number }[] | null;
  summary?: PlanSummary | null;
}
/** What one pace of everyday spending leads to (domain/plan_summary.py): read from the forecast's own runs. */
export interface PaceOutcome {
  daily: number;
  firstNegative: string | null;
  shortfall: number;
  recovers: boolean;
  minBalance: number;
  minDate: string;
  nextIncome: string | null;
  cause: { date: string; name: string; amount: number; confirmed?: boolean }[];
  /** null under 90 days of history (ADR-0003). */
  pShortfall?: number | null;
}
/** The summary of the balance forecast; the screen only puts it into words (SoT-018). */
export interface PlanSummary {
  basis: "stated" | "history";
  plan: PaceOutcome;
  fact: PaceOutcome | null;
  focus: "plan" | "fact";
  fixes: { dailyCap: number | null; setAside: number; paymentsExceed: boolean } | null;
  runwayMonths: number | null;
  dti: number | null;
}
export interface ForecastQuality {
  method: string;
  version: string;
  source: string;
  origins: number;
  baseline: string | null;
  /** Error of the 30-day spending sum as a share of what was spent: this method and the old one. */
  wape30: number;
  baselineWape30: number;
  /** Horizon in days ("30", "60", "90") -> share of cases the 80% band of the balance held the truth. */
  intervalCoverage: Record<string, number>;
}

export type DashboardSummary = S["DashboardSummaryOut"];

export type Insight = S["InsightOut"];

export type RuleKind = "per_day" | "percent_income" | "percent_of" | "fixed_plus" | "formula";
export interface RuleIn {
  kind: RuleKind;
  params: Record<string, string | number>;
  expression?: string | null;
}
/** How an amount is computed; amounts are null when an input is unknown (never 0). */
export interface RuleInfo {
  kind: RuleKind;
  params: Record<string, string | number>;
  expression: string;
  validFrom: string;
  amountThisMonth: number | null;
  explanation: string;
  estimate: boolean;
  overridden?: boolean;
  missing?: string | null;
  amountsByMonth: Record<string, number | null>;
}
export type RulePreview = S["RulePreviewOut"];
/** Operations whose description fits the mask are payments of the obligation. */
export interface MatchRule {
  id: string;
  pattern: string;
  operations: number;
}
export interface MatchPreview {
  error?: string | null;
  total: number;
  skipped: number;
  items: {
    transactionId: string;
    date: string;
    amount: number;
    currency: string;
    merchant: string;
    linkedTo?: string | null;
    linked?: boolean;
  }[];
}
export type PaymentStatus = "paid" | "marked" | "partial" | "unpaid" | "unknown" | "upcoming";
export interface PaymentHistoryMonth {
  month: string;
  coveredDays: number;
  items: {
    obligationId: string;
    name: string;
    date: string;
    amount: number;
    paid: number;
    left: number;
    status: PaymentStatus;
  }[];
}
export interface LinkCandidates {
  total: number;
  items: MatchPreview["items"];
}
/** An expense that repeats weekly or monthly and is not among the payments yet. */
export type ObligationCandidate = S["ObligationCandidateOut"];
export interface ObligationPayment {
  transactionId: string;
  date: string;
  amount: number;
  currency: string;
  merchant: string;
  month: string;
  pattern?: string | null;
  rejected: boolean;
  manual?: boolean;
}
export interface Obligation {
  rule?: RuleInfo | null;
  matchRules?: MatchRule[];
  linkedOperations?: number;
  markedPaid?: string[];
  paidByMonth?: Record<string, number>;
  leftByMonth?: Record<string, number>;
  startsAt?: string | null;
  baseAmount?: number;
  amountHistory?: { from: string; amount: number }[];
  id: string;
  name: string;
  kind:
    | "credit"
    | "installment"
    | "rent"
    | "subscription"
    | "utility"
    | "tax"
    | "education"
    | "savings"
    | "alimony"
    /** a debt to a person without a schedule: paid by choice */
    | "private";
  currency?: Currency;
  rate?: number;
  subItems?: { name: string; amount: number }[] | null;
  amount: number;
  dayOfMonth: number;
  /** the last day it may be paid; the limit still counts it on `dayOfMonth` */ payUntil?:
    number | null;
  endsAt?: string | null;
  confirmed: boolean;
  rejected?: boolean;
  detected?: boolean;
  categoryId?: string | null;
  debtLeft?: number | null;
  /** the day `debtLeft` was typed for; GET /loans has the debt left now */ debtLeftOn?:
    string | null;
  principal?: number | null;
  interestRate?: number | null;
  /** loans: fixed fine for a missed payment; null = not stated */ lateFee?: number | null;
  /** loans: penalty, % of the payment per day overdue; null = not stated */ lateRateDay?:
    number | null;
  /** the user's own place (1 first .. 5 last) when the money does not cover all; null = by its kind */
  limitLevel?: number | null;
  /** savings: the own account it tops up (its top-ups pay the month) */ accountId?: string | null;
  /** the amount was guessed from irregular top-ups: «уточните сумму» */ amountEstimated?: boolean;
  /** this month's amount without the season */ stepAmount?: number;
  /** 12 multipliers by calendar month, January first */ season?: number[] | null;
  /** an item with a season or an end: the amount of each of 24 months, 0 = none */
  monthly?: Record<string, number> | null;
}
export type ObligationIn = Pick<Obligation, "name" | "kind" | "amount" | "dayOfMonth"> & {
  payUntil?: number | null;
  currency?: Currency;
  endsAt?: string | null;
  startsAt?: string | null;
  category?: string | null;
  debtLeft?: number | null;
  debtLeftOn?: string;
  principal?: number | null;
  interestRate?: number | null;
  lateFee?: number | null;
  lateRateDay?: number | null;
  subItems?: { name: string; amount: number }[] | null;
  season?: number[] | null;
  limitLevel?: number | null;
};
export type Decision = { confirmed?: boolean; rejected?: boolean };
/** dti is null when the month has no usable income (no income, or far below the confirmed expected one). */
export type DtiPoint = S["DtiPointOut"];
/** Income, spending and own moves of the operations a list shows (GET /transactions/totals, same filters). */
export interface TxTotals {
  income: number;
  expense: number;
  own: number;
  unconverted: number;
  /** early loan repayments: not in expense */ debtExtra?: number;
}
/** Loans and instalments (GET /loans, services/loans): every figure is the server's, in tenge. */
export type LoanPayment = S["LoanPaymentOut"];
export interface Loan {
  id: string;
  name: string;
  kind: "credit" | "installment";
  confirmed: boolean;
  payment: number;
  dayOfMonth: number;
  principal?: number | null;
  interestRate?: number | null;
  debtTyped?: number | null;
  debtTypedOn?: string | null;
  debtLeft?: number | null;
  debtEstimated?: boolean;
  /** The day of the bank's debt certificate; overdue on that day, 0 = none. */
  certificateOn?: string | null;
  overdue?: number | null;
  plannedPaid: number;
  extraPaid: number;
  interest: number;
  extraThisMonth: number;
  extraTotal: number;
  endsAt?: string | null;
  closesAt?: string | null;
  next?: { date: string; amount: number; overdue: boolean } | null;
  /** estimate by the payment and the rate; empty without a debt left */ schedule?: LoanScheduleRow[];
  scheduleInterest?: number | null;
  lateFee?: number | null;
  lateRateDay?: number | null;
  /** 10 days of delay by the two numbers above; null when neither is stated */ lateExample?:
    number | null;
  payments: LoanPayment[];
}
export type LoanScheduleRow = S["LoanScheduleRow"];
export type LoanPrepay = S["LoanPrepayOut"];
export type UnassignedLoanPayment = S["UnassignedLoanPaymentOut"];
export interface Loans {
  items: Loan[];
  debtLeft?: number | null;
  known: number;
  extraThisMonth: number;
  unassigned: UnassignedLoanPayment[];
}
export type DtiPayment = S["DtiPaymentOut"];

export type IncomeSource = S["IncomeSourceOut"];
export type IncomeReceipt = S["IncomeReceiptOut"];
export type IncomeIn = Pick<IncomeSource, "name" | "amount" | "dayOfMonth"> & {
  dayFrom?: number | null;
  currency?: Currency;
  amountMin?: number | null;
  amountMax?: number | null;
  kind?: IncomeKind;
  endsAt?: string | null;
  season?: number[] | null;
};

/** Type of an income: help from relatives counts only when the user marks it. */
export type IncomeKind = "salary" | "family_help" | "rental" | "alimony" | "other";

export type AssetKind = "property" | "vehicle" | "other";
/** Property the user owns: counts in capital, never in the liquid money. `equity` = value minus the lien. */
export type Asset = S["AssetOut"];
export type AssetIn = Omit<Asset, "id" | "equity">;
export type Capital = S["CapitalOut"];
export type ReportSection = "resilience" | "income" | "obligations" | "capital";
export interface BankReport {
  asOf: string;
  generatedOn: string;
  name: string;
  modelVersion: string;
  sections: ReportSection[];
  dataThrough: string | null;
  currency: "KZT";
  resilience?: {
    score: number;
    pShortfall?: number | null;
    pShortfallPlan?: number | null;
    runwayMonths: number;
    components: { name: string; status: Status; value: string }[];
  } | null;
  income?: {
    items: {
      name: string;
      kind: IncomeKind;
      amount: number;
      amountMin: number | null;
      amountMax: number | null;
      dayOfMonth: number;
    }[];
    monthly: number | null;
    monthlyLow: number | null;
  };
  obligations?: {
    items: { name: string; kind: Obligation["kind"]; amount: number; debtLeft: number | null }[];
    monthly: number | null;
    debtLeft: number | null;
  };
  capital?: {
    accounts: {
      bank: string;
      name: string;
      kind: AccountKind | null;
      balance: number | null;
      asOf: string | null;
    }[];
    assets: Asset[];
    accountsTotal: number | null;
    assetsTotal: number | null;
    liens: number | null;
    total: number | null;
  };
}

export type ResilienceComponent = S["ResilienceComponentOut"];
export type Resilience = S["ResilienceOut"];

/** The first gap of the money calendar (GET /radar, services/gap_radar.out): the server's own figures. */
export interface Radar {
  ready: boolean;
  gap?: {
    date: string;
    about: number;
    level: "small" | "deep" | string;
    nextIncome: string | null;
    message: string;
  } | null;
}

export type Shock = S["Shock"];
export interface ScenarioPreset {
  id: string;
  name: string;
  description: string;
  shocks: Shock[];
  /** published numbers beside the scenario (labour market for a loss of work): never an input */
  reference?: ReferenceNumber[];
}
export interface ReferenceNumber {
  label: string;
  value: string;
  period: string;
  source: string;
  url: string;
  old: boolean;
  note: string;
}
export type ScenarioResult = S["ScenarioResultOut"];
export type SavedScenario = S["SavedScenarioOut"];
export type PersonalInflation = S["PersonalInflationOut"];

export type GoalContribution = S["GoalContributionOut"];
export interface Goal {
  id: string;
  name: string;
  target: number;
  saved: number;
  monthly: number;
  deadline: string;
  contributions?: GoalContribution[];
  savedThisMonth?: number;
  /** Where the money lies: a linked goal has saved = the account balance in tenge, contributions are not added. */
  accountId?: string | null;
  linked?: boolean;
  accountName?: string | null;
  accountKind?: AccountKind | null;
  accountCurrency?: AccountCurrency | null;
  /** Date of the balance behind `saved`; null on a linked goal means the balance is unknown. */
  accountBalanceAsOf?: string | null;
  /** «Зачем эта цель» in the user's words: personal, only the owner gets it (staff get null). */
  why?: string | null;
  /** A sinking fund («копилка») of this yearly mandatory payment: its target and month follow the payment. */
  plannedId?: string | null;
  fund?: GoalFund | null;
  /** «Это моя подушка»: the account of the goal stays in «Запас спокойствия». */
  isReserve?: boolean;
  /** Active store promotions on the goal's subject (backend services/promos.py); empty or absent: show nothing. */
  promos?: GoalPromo[];
}
export type GoalPromo = S["GoalPromoOut"];
/** backend services/sinking.py: `contribution` is what to put aside this month. */
export type GoalFund = S["GoalFundOut"];
export type GoalPatch = Partial<Pick<Goal, "name" | "target" | "monthly" | "deadline">> & {
  accountId?: string | null;
  why?: string | null;
  isReserve?: boolean;
};
export type WithdrawalIn = ContributionIn;
export interface ContributionIn {
  amount: number;
  date: string;
  note?: string | null;
}
/** From the server's one owner (services/goals.outlook, SoT-013): the screen shows these fields, it does not compute them. */
export type GoalProjection = S["GoalProjectionOut"];

export interface MerchantRule {
  id: string;
  merchant: string;
  categoryId: string;
  kind?: TxKind | null;
}

/** A smart insight from the knowledge base: fact from computed data, one action that only opens a view. */
export interface SmartCard {
  key: string;
  entryId: string;
  title: string;
  text: string;
  fact: string;
  module: string;
  tab: string;
  actionLabel: string;
  actionIntent: "review_data" | "review_scenario";
  tier: number;
  tierName: string;
  rank: number;
  critical: boolean;
  why: {
    signal?: string | null;
    formula: string;
    inputs: Record<string, unknown>;
    evidence: string[];
    asOf: string;
    kbVersion: string;
    entryVersion: string;
    status?: string;
    how?: string[];
  };
}

/** The notification centre (GET /notifications): facts only, the words are lib/notifications.ts. */
export type NotificationKind =
  | "payment_due"
  | "payment_late"
  | "planned_due"
  | "insight"
  | "review"
  | "import"
  | "gap_ahead"
  | "income_ends"
  | "weekly"
  | "budget"
  | "unusual";
export interface AppNotification {
  id: string;
  kind: NotificationKind;
  level: "danger" | "warn" | "info";
  /** The day it is about (YYYY-MM-DD). */
  date: string;
  /** «view?params#block» of the navigator, like a smart card's tab. */
  target: string;
  read: boolean;
  facts: Record<string, unknown>;
}
export type Notifications = S["NotificationsOut"];

/** The savings stream of the notification centre (GET /assistant/messages). */
export type FeedKind = "payday_plan" | "milestone" | "missed" | "no_income";
export interface FeedMessage {
  id: string;
  kind: FeedKind;
  level: "danger" | "warn" | "info";
  facts: Record<string, unknown>;
  status: "unread" | "read" | "acted";
  createdAt: string;
}
export interface Feed {
  enabled: boolean;
  items: FeedMessage[];
  unread: number;
}
export type FeedAction = "read" | "saved" | "later" | "off" | "dismiss";

export type PaydayHeavy = S["PaydayHeavyOut"];
export type PaydayVariant = S["PaydayVariantOut"];
export type PaydayRow = S["PaydayRowOut"];
export type PaydaySplit = S["PaydaySplitOut"];
export type PaydayVariantName = "careful" | "usual" | "active";
/** «Распределить зарплату» (GET /assistant/plan): the money fields come with status ready and gap only. */
export interface PaydayPlan {
  status: "ready" | "gap" | "no_payout" | "no_needs" | "no_limit" | "off";
  applied: boolean;
  payout?: { date: string; amount: number; transactionIds: string[] } | null;
  available?: number | null;
  /** Planned incomes sure to come before the next payout. */
  coming?: number | null;
  mandatory?: number | null;
  needs?: number | null;
  cushion?: number | null;
  free?: number | null;
  /** The part of `free` that has already come: only it can be put aside. */
  canSave?: number | null;
  shortfall?: number | null;
  until?: string | null;
  days?: number | null;
  share?: {
    pct: number;
    reason: "history" | "stretch" | "cut" | "default";
    periods: number;
  } | null;
  /** The money after payments, and the needs, by the end of each stretch between planned incomes. */
  stages: { days: number; until: string; money: number; needs: number }[];
  heavy: PaydayHeavy[];
  variants: Partial<Record<PaydayVariantName, PaydayVariant>>;
  /** The rows of «Распределить зарплату» with the values the window opens with. */
  rows: PaydayRow[];
  /** The salary as the person split it, until the day before the next payout. */
  split: PaydaySplit | null;
}
export type PaydayApply = S["PaydayApplyIn"];

export interface InsightSettings {
  thresholds: {
    key: string;
    label: string;
    unit: "money" | "share" | "days" | "months";
    value: number;
    default: number;
    isDefault: boolean;
  }[];
  sensitive: { id: string; title: string; enabled: boolean }[];
  /** Reminders: on by default, the user can turn them off. */
  reminders?: { id: string; title: string; enabled: boolean }[];
}

export type SplitItem = S["SplitItemOut"];
export type DailyNeed = S["DailyNeedOut"];
export type DailyNeedIn = Pick<DailyNeed, "name" | "amount" | "period"> & {
  coveredBy?: string | null;
};
/** One server calculation for the overview; null = not computed because an input is unknown. */
export type LiquidAccount = S["LiquidAccountOut"];
/** The savings reserve: how many days the savings cover the essential expenses of a month with no income. */
export type Reserve = S["ReserveOut"];
export type LimitMessage = S["LimitMessageOut"];
/** «Могу ли я потратить»: one purchase today against the daily limit; the server decides, the screen words it. */
export type SpendCheck = S["SpendCheckOut"];
export interface MoneyPlan {
  asOf: string;
  liquid: number | null;
  liquidForeign: number;
  protected: number;
  plan: {
    days: number;
    until: string;
    /** To the day before the nearest confirmed payout, or a fixed number of days when none is ahead. */
    horizon: "income" | "fixed";
    committed: number;
    needs: number;
    safeDaily: number;
    deficit: number;
    /** Planned one-off incomes inside the horizon that are not received yet: the limit counts each from the day after its date. */
    incoming: { date: string; amount: number }[];
    /** The day of the horizon (1 = today) whose money per day fixes the limit: the limit is `tightLeft` ÷ `tightDay`, rounded down. */
    tightDay: number;
    /** The money left on that day after the payments, the needs and the planned income up to it. */
    tightLeft: number;
    /** The parts of `tightLeft`: accounts − `tightPayments` − `tightNeeds` + `tightIncome`, all up to that day. */
    tightPayments: number;
    tightNeeds: number;
    tightIncome: number;
    /** The whole daily budget, everyday needs included; `freeDaily` (= `safeDaily`) is what is left over the needs. */
    limitDaily: number;
    freeDaily: number;
    /** The confirmed payments inside the horizon, by date: they add up to `committed`. */
    payments?: { date: string; name: string; amount: number }[];
    /** The server picks the mode: "needs" = the money covers the needs but not every payment, "survival" = not even the
     * needs. The screen never works it out. */
    mode: "normal" | "needs" | "survival";
    needsDaily: number;
    /** Where the needs come from; "minimum" is the subsistence minimum, "payments" = food is kept as a payment. */
    needsSource: "stated" | "history" | "minimum" | "payments";
    deficitDate: string | null;
    /** Full days the money lasts with no income; null = past the next payout (or further than half a year). */
    runwayDays: number | null;
    /** How much of `committed` the money left after the needs covers. */
    paymentsCover: number;
    /** The payments in the order the money covers them. */
    paymentOrder: { date: string; name: string; amount: number; level: number; covered: boolean }[];
    /** Payments by choice (a debt to a person) the money does not reach: not in `committed`. */
    skipped?: { name: string; amount: number }[];
    /** People counted in the needs on top of the user: only with the subsistence minimum. */
    dependents?: number;
    /** A big one-off income: how much of it waits outside the limit, and whether the user took all of it in. */
    windfall?: { id: string; held: number; include: boolean } | null;
    /** Payouts that did not come on their day: the user is asked, the limit waits for the next one as usual. */
    late?: { id: string; name: string; date: string; amount: number }[];
    /** The limit with a probability, an experiment next to the simple one: `chance` is the share of futures where the
     * simple limit lasts to the next payout; `delaysKnown` = every awaited payout has enough history behind its delay. */
    odds?: {
      limitDaily: number;
      chance: number;
      confidence: number;
      delaysKnown: boolean;
      delaysVary: boolean;
    } | null;
    /** They choose words, never figures. */
    tags: string[];
    /** The one message of the limit with one next step, worded by the server (limit_messages.json). `tag` is null for
     * the plain message of the mode. */
    message: LimitMessage | null;
  } | null;
  /** The accounts behind `liquid`: the available part of each, their tenge add up to it. */
  liquidAccounts: LiquidAccount[];
  /** What `protected` is made of; the amounts add up to it. */
  protectedItems: { name: string; amount: number }[];
  /** Money of the accounts as the overview shows it (the server counts it; null = nothing to count). */
  accounts: {
    reserve: Reserve;
    savings: number | null;
    total: number | null;
    onGoalAccounts: number;
    frozen: number;
    reserveDays: number | null;
    reserveDaysWithEarly: number | null;
  };
  /** Forecast money inside the limit's horizon that is not confirmed; `deficit` is the shortage if it arrived.
   * Used for wording only: `plan` never counts it. "due" is a confirmed payout of today or the last days with no
   * income operation yet. */
  expected: {
    deficit: number;
    items: {
      type: "due" | "regular" | "planned";
      id: string;
      name: string;
      date: string;
      amount: number;
    }[];
  } | null;
  needs: DailyNeed[];
  needToday: number | null;
  /** Everyday spending of the seven days that end with the latest operation; null without operations. */
  week?: { date: string; amount: number }[] | null;
  suggestedDaily: number | null;
  /** Fact of this month: average everyday spending per day covered by statements. */
  everyday: {
    perDay: number;
    total: number;
    days: number;
    calendarDays: number;
    from: string;
    to: string;
    lastOperation: string | null;
    foreign: number;
    unconverted: number;
  } | null;
  everydayKnown: boolean;
  setAside: {
    amount: number | null;
    free: number | null;
    missing: ("accounts" | "needs" | "income")[];
    items: SplitItem[];
    days: number;
    hasTargets: boolean;
    strategy?: "save" | "normal" | "max" | null;
  };
  /** The three spending paces on top of the limit (server: services/spend_strategy.py, SoT-015); null = no limit. */
  strategies: SpendStrategies | null;
}
export type SpendStrategyId = "save" | "normal" | "max";
/** Everyday spending per day, needs included, over the limit's horizon. max >= normal >= save always. */
export type SpendStrategies = S["SpendStrategiesOut"];
export type SpendPreset = S["SpendPresetOut"];
export type AllocationRule = S["AllocationRuleOut"];
export type IncomeAllocations = S["IncomeAllocationsOut"];

/** auto = computed; manual = the user's override; fallback = typed value used until it can be computed;
 * partial = only payments are known, not used in calculations. */
export type BasisSource = "auto" | "manual" | "fallback" | "partial" | "none";
export type PlanBasis = S["PlanBasisOut"];

/** «Откуда это число»: what went into a figure (backend/app/explain). Amounts are in major units. */
export type ExplainRef = S["ExplainRefOut"];
export type ExplainItem = S["ExplainItemOut"];
export type ExplainInput = S["ExplainInputOut"];
export type ExplainStep = S["ExplainStepOut"];
export interface Explain {
  id: string;
  title: string;
  summary: string;
  unit: "money" | "days" | "months" | "points" | "percent";
  currency: string;
  value: number | null;
  subject: string | null;
  missing: string[];
  how: string[];
  asOf: string;
  modelVersion: string;
  calcVersion: string;
  formula: string;
  sources: string[];
  inputs: ExplainInput[];
  steps: ExplainStep[];
  notes: string[];
  /** Calculation log: only with `?log=1` and only outside production (lib/calc-log.ts). */
  log?: CalcLogTree;
}

/** Property of the user (backend/app/stress). Amounts in tenge. */
export interface AssetRow {
  id: string;
  kind: AssetKind;
  typeLabel: string;
  name: string;
  value: number;
  valuedOn: string;
  income: number | null;
  encumbrance: number;
  stale: boolean;
  daysMin: number;
  daysMax: number;
  discountPctMin: number;
  discountPctMax: number;
  commissionPct: number;
  priceLow: number;
  priceHigh: number;
  netLow: number;
  netHigh: number;
  net: number;
  arrivalMonth: number;
}
export type ReserveLevel = "ok" | "warn" | "risk";
/** Cushion in months: how long money and sellable property last with no income. `status: "temporary"` = reference values are placeholders. */
export interface Cushion {
  asOf: string;
  missing: ("cash" | "expenses")[];
  source: string;
  status: string;
  targetMonths: number;
  capMonths: number;
  assets: AssetRow[];
  cash: number | null;
  expenses: number | null;
  monthsCash: number | null;
  monthsWithAssets: number | null;
  margin: number | null;
  level: ReserveLevel | null;
}
export type Currency = "KZT" | "USD" | "EUR" | "RUB";

/** «Мой путь» on the server: XP and level, five stations, whether the companion is hidden. */
export interface PathStation {
  id: string;
  label: string;
  skill: string;
  xp: number;
  hint: string;
  status: "done" | "current" | "ahead";
  doneOn: string | null;
}
export interface PathState {
  xp: number;
  level: number;
  levelXp: number;
  levelSize: number;
  current: string | null;
  stations: PathStation[];
  companionHidden: boolean;
  model: string;
  /** Daily actions: each pays once a day, together not more than `capXp`. */
  today: PathAction[];
  todayXp: number;
  capXp: number;
  yesterday: PathAward[];
}
export type PathAward = S["PathAwardOut"];
export type PathAction = S["PathActionOut"];
export interface PathSync extends PathState {
  new: PathAward[];
  newActions: PathAward[];
  levelUp: boolean;
}

/** Which days the imported statements cover (GET /coverage). Accounts kept by hand are not listed. */
export type CoverageSpan = S["CoverageSpan"];
export interface AccountCoverage {
  accountId: string;
  bank: string;
  name: string;
  coveredFrom: string;
  coveredTo: string;
  coveredDays: number;
  /** days from the end of the newest statement to today */ daysSinceLast: number;
  /** days between statements: their operations are missing */ gaps: CoverageSpan[];
  /** a current account with no operation for 30+ days inside its statements */ quiet: CoverageSpan[];
}
export interface Coverage {
  accounts: AccountCoverage[];
  historyDays: number;
  needDays: number;
  enough: boolean;
}

/** «Сравнить два варианта» (services/decisions, SoT-018): one decision of a variant. */
export interface IdeaDecision {
  type: "purchase" | "once" | "monthly" | "prepay" | "exchange";
  enabled: boolean;
  name: string;
  /** Tenge; null while the field is empty (unknown, never 0). */
  amount: number | null;
  date: string;
  direction?: "expense" | "income";
  /** purchase: instalment months (empty or 1 = at once); monthly: how many months (empty = open-ended). */
  months?: number | null;
  loanId?: string | null;
  mode?: "term" | "payment";
  /** exchange: `amount` is in dollars, in hand on `date`, sold on `until` at `rate` (today's when null). */
  until?: string | null;
  rate?: number | null;
}
export interface IdeaMetrics {
  firstNegative: string | null;
  minBalance: number;
  minDate: string;
  endBalance: number;
  pShortfall: number;
  score: number;
  runwayMonths: number;
  dti: number;
}
export interface IdeaLoan {
  index: number;
  loanId: string;
  name: string;
  paid: number;
  leftAt: number;
  paymentBefore: number;
  paymentAfter: number;
  monthsBefore: number | null;
  monthsAfter: number | null;
  interestSaved: number;
}
export interface Variant {
  result: IdeaMetrics;
  points: BalancePoint[];
  loans: IdeaLoan[];
}
export interface Comparison extends Forecasted {
  until: string;
  variants: Variant[];
}

// ---- the assistant's chips
export type Assistant = S["AssistantOut"];
export type AssistantAnswer = S["AssistantAnswerOut"];
export type AssistantChatAnswer = S["AssistantChatOut"];
export type ChatHistory = S["ChatHistoryOut"];
export type ChatTurn = S["ChatTurnOut"];

// ---- the weekly challenge: one category, a limit for seven days
export interface ChallengeState {
  category: string;
  name: string;
  limit: number;
  spent: number;
  usual: number;
  startsOn: string;
  endsOn: string;
  daysLeft: number;
  finished: boolean;
  known: boolean;
  saved: number | null;
  reserveDays: number | null;
}
export type ChallengeChoice = S["ChallengeChoiceOut"];
export interface Challenge {
  current: ChallengeState | null;
  choices: ChallengeChoice[];
}

// ---- «Итоги месяца»: the month as a story (backend/app/services/month_story.py)
export interface StoryCard {
  key: "month" | "category" | "biggest" | "reserve" | "changes" | "step";
  title: string;
  value: number | null;
  unit: string | null;
  text: string;
  extra: Record<string, unknown>;
}
export interface MonthStory {
  period: string;
  eligible: boolean;
  reason?: string | null;
  coverage: number;
  cards: StoryCard[];
}

// ---- subcategories inside a category and the short survey about them
export interface Subcategory {
  id: string;
  category: string;
  label: string;
  emoji: string;
  custom: boolean;
  hidden: boolean;
  keywords: string[];
}
export interface SubcategoryGroup {
  category: string;
  subcategories: Subcategory[];
}
export type SubSource = "data" | "answers" | "typical";
export interface SubLine {
  subId: string;
  label: string;
  emoji: string;
  share: number;
  low: number;
  high: number;
  amount: number;
  factShare: number;
  source: SubSource;
  places: string[];
  ticket: number | null;
  visits: number | null;
}
export interface SubBreakdown {
  category: string;
  months: number;
  monthly: number;
  ops: number;
  hasSubcategories: boolean;
  answered: boolean;
  top: string | null;
  restShare: number;
  unnamedOps: number;
  unknownOps: number;
  lines: SubLine[];
}
export interface SubChip {
  id: string;
  label: string;
  emoji: string;
  custom: boolean;
  level: number;
  ticket: number | null;
  typical: number | null;
  hint: number[] | null;
}
export type SubPlace = S["SubPlaceOut"];
export interface SubCard {
  category: string;
  name: string;
  monthly: number;
  firstChips: number;
  chips: SubChip[];
  places: SubPlace[];
}
export type SubChoice = S["SubChoice"];

/** «С чего начать экономить» (GET /savings-start); sums are in tenge. */
export type SpendLimit = S["SpendLimitOut"];
export type SavingsPlace = S["SavingsPlaceOut"];
export type SavingsCategory = S["SavingsCategoryOut"];
export type SavingsQuickWin = S["SavingsQuickWinOut"];
export interface SavingsStep {
  id: string;
  kind: "place" | "subs" | "group" | "weekly";
  ref: string | null;
  name: string | null;
  visits: number | null;
  amount: number | null;
  suggested: number | null;
  keys?: string[];
  xp: number;
  index: number;
  total: number;
}
export interface SavingsStart {
  potential: number | null;
  months: number;
  cutShare: number;
  potentialLines: { name: string; monthly: number; part: number }[];
  places: SavingsPlace[];
  categories: SavingsCategory[];
  quickWins: SavingsQuickWin[];
  groups: {
    id: number;
    label: string;
    keys: string[];
    monthly: number;
    target: SpendLimit | null;
  }[];
  coffeeSuggestion: { label: string; keys: string[]; monthly: number } | null;
  uncoveredShare: number;
  step: SavingsStep | null;
  done: { id: string; kind: SavingsStep["kind"]; name: string | null }[];
  weekly: boolean;
}

/** Switches of /admin → «Функции» (backend/app/features.py). */
export type FeatureKey =
  | "section.home"
  | "section.plan"
  | "section.transactions"
  | "section.goals"
  | "section.quests"
  | "imports"
  | "imports_local"
  | "assistant"
  | "savings_start"
  | "challenge"
  | "compare"
  | "month_story"
  | "survey"
  | "personal_inflation"
  | "rates_widget"
  | "spend_strategy";
export interface Features {
  on: Partial<Record<FeatureKey, boolean>>;
  overview: "smart" | "static";
}
/** Words for every visitor; null = nothing to say (registration: null = open). */
export type SiteState = S["SiteStateOut"];

/** A remembered answer «statements of this card go to this account» (chosen by hand in an import). */
export type StatementLink = S["StatementLinkOut"];

/** A dream: stages (goals) in order with the dates of each as a range (server: services/dreams.py). */
export type Dream = S["DreamOut"];
export type DreamIn = S["DreamIn"];

/** Prices of a city: official, from people (several different), own (server: services/people_prices.py). */
export type Prices = S["PricesOut"];
export type PriceRow = S["PriceRowOut"];
export type PriceIn = S["PriceIn"];

/** «Свой отчёт» (GET /reports/custom): tenge, or a count of operations. */
export type CustomReport = S["CustomReportOut"];
