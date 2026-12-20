// API contract types (mirror of architecture.md §5). Amounts are in tenge (major units) for the UI;
// when docs/openapi.json lands, replace this file with generated types (openapi-typescript).
import type { CalcLogTree } from "@/lib/calc-log";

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
  /** the person's category choices help others as anonymous hints */ shareCategoryVotes?: boolean;
  /** forecast: payments (not loans) and incomes grow by official inflation; off by default */
  indexPayments?: boolean;
  indexIncome?: boolean;
}
export type ProfilePatch = Partial<
  Pick<
    User,
    | "name"
    | "city"
    | "timezone"
    | "plannedIncome"
    | "essentialExpenses"
    | "workHours"
    | "dependents"
    | "phone"
    | "language"
    | "avatar"
    | "tourDone"
    | "shareCategoryVotes"
    | "indexPayments"
    | "indexIncome"
  >
>;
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
export interface Rate {
  currency: string;
  rate: number;
  rateDate: string;
  fetchedAt?: string | null;
  source: string;
  stale: boolean;
}
export interface Rates {
  base: "KZT";
  source: string;
  rates: Rate[];
}
export interface Account {
  /** balance / currentBalance are in the account currency; *Kzt fields are tenge at the latest official rate. */
  id: string;
  bank: string;
  name: string;
  currency: AccountCurrency;
  balance: number;
  rate?: number | null;
  rateDate?: string | null;
  rateStale?: boolean;
  balanceKzt?: number | null;
  currentBalanceKzt?: number | null;
  revaluationKzt?: number | null;
  /** Frozen money (deposit until a date): in capital, not in the liquid pool, Safe-to-Spend or reserve days. */
  frozenUntil?: string | null;
  frozenAmount?: number | null;
  availableBalance?: number | null;
  frozenKzt?: number | null;
  availableKzt?: number | null;
  interestRate?: number | null;
  /** A credit card: the bank's limit inside the balance, and how much of it is used (account currency). */
  creditLimit?: number | null;
  creditDebt?: number | null;
  earlyWithdrawal?: "yes" | "no" | "lose_interest" | null;
  /** Last digits of the card/account number from statements ("*1234"). */
  numberMask?: string | null;
  kind?: AccountKind | null;
  confirmed?: boolean;
  /** Savings or deposit: transfers into this account count as spending. */
  countTopups?: boolean;
  /** false: no checkpoint or statement balance, `balance` is a placeholder and must not be shown as 0. */
  balanceKnown?: boolean;
  balanceAsOf?: string | null;
  balanceSource?: "manual" | "statement" | null;
  /** Checkpoint plus manual operations after it; null when the balance is unknown. */
  currentBalance?: number | null;
}
export type Availability = Partial<
  Pick<Account, "frozenUntil" | "interestRate" | "earlyWithdrawal" | "creditLimit">
> & { frozenAmount?: number | null };
export interface SavingsMask {
  id: string;
  pattern: string;
  operations: number;
}
export interface AccountIn extends Availability {
  bank: string;
  name: string;
  kind: AccountKind;
  currency?: AccountCurrency;
  balance?: number | null;
  balanceAsOf?: string | null;
}
export interface TransferPairIn {
  transactionId: string;
  accountId: string;
  amount?: number | null;
  createMissing?: boolean;
}
export interface TransferIn {
  fromAccountId: string;
  toAccountId: string;
  amount: number;
  toAmount?: number | null;
  date: string;
  note?: string | null;
  requestId: string;
  goalId?: string | null;
}
export interface TransferCandidate {
  outId: string;
  inIds: string[];
}
export interface Checkpoint {
  id: string;
  accountId: string;
  balance: number;
  asOf: string;
  source: "manual" | "statement";
}
export type TxKind =
  | "expense"
  | "income"
  | "income_salary"
  | "income_other"
  | "income_interest"
  | "transfer_own"
  | "transfer_third_party";

export interface Category {
  id: string;
  name: string;
  color: string;
  custom?: boolean;
  hidden?: boolean;
  system?: boolean;
  builtinName?: string | null;
  used?: number;
  /** Necessary for the spending strategies ("hard saving" still pays for it); `essentialDefault` is the value before the user switched it (SoT-015). */
  essential?: boolean;
  essentialDefault?: boolean;
}
/** `essential: null` brings the default back. */
export interface CategoryPatch {
  name?: string | null;
  hidden?: boolean;
  essential?: boolean | null;
}
/** What most people choose for this merchant (shared registry, SoT-016). A suggestion: it changes nothing until accepted. */
export interface CategoryHint {
  categoryId: string;
  /** of the people who marked the merchant, rounded to 10 %; null for the catalogue */ share:
    number | null;
  /** people: enough people agree; catalog: a well-known merchant of Kazakhstan, people have not decided yet */ basis?:
    "people" | "catalog";
}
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
export interface TransactionIn {
  accountId: string;
  date: string;
  amount: number;
  merchant: string;
  category?: string | null;
  kind?: TxKind | null;
  note?: string | null;
  unplanned?: boolean;
}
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
}
export type PlannedIn = Pick<
  PlannedPayment,
  "name" | "direction" | "amount" | "dueOn" | "repeat" | "mandatory" | "movable"
> & {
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
export interface AccountUsage {
  operations: number;
  transferLegs: number;
  imports: number;
  plannedPayments: number;
  shares: number;
  checkpoints: number;
  goalMoves: number;
}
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
export interface ImportUndo {
  operations: number;
  /** the person changed them */ edited: number;
  /** tied to a payment, an income or a goal */ linked: number;
  /** sides of a transfer pair: the other side stays */ transfers: number;
  /** the balance from the statement leaves */ checkpoint: boolean;
  /** the import created the account and nothing else is in it */ removesAccount: boolean;
  /** made before 2026-12-10: the balance and the account link are put back by a rule, worth checking */ legacy?: boolean;
}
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
}
/** Tie a goal to the deposit: link `goalId` (a housing goal without an account) or create a goal `name`. */
export interface GoalProposal {
  accountId: string;
  accountName: string;
  name: string;
  goalId?: string | null;
  goalName?: string | null;
}
/** The monthly top-up found in the deposit's statement, waiting for the user's decision; `estimated`: check the amount. */
export interface TopupPayment {
  id: string;
  name: string;
  amount: number;
  dayOfMonth: number;
  currency?: string;
  estimated?: boolean;
}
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

export interface MonthEndForecast extends Forecasted {
  month: string;
  spentSoFar: number;
  median: number;
  low: number;
  high: number;
  prevMonth: number;
  pacePerDay: number;
  drivers: { label: string; delta: number }[];
  /** "stated": spending from the daily needs, no band (history too short); "history": drawn from operations. */
  basis?: "history" | "stated";
  /** Of spentSoFar / prevMonth: loan and instalment payments, early repayments included. */
  creditSoFar?: number;
  prevCredit?: number;
}
export interface BalancePoint {
  date: string;
  p10: number;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
}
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
  /** Risk days at the pace of the last months (when `history` is there). */
  historyRiskDays?: { date: string; reason: string; pBelowZero: number }[] | null;
  summary?: PlanSummary | null;
}
/** What one pace of everyday spending leads to (services/plan_summary.py): read from the forecast's own runs. */
export interface PaceOutcome {
  daily: number;
  firstNegative: string | null;
  shortfall: number;
  recovers: boolean;
  minBalance: number;
  minDate: string;
  nextIncome: string | null;
  cause: { date: string; name: string; amount: number; confirmed?: boolean }[];
  pShortfall: number;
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

export interface DashboardSummary {
  month: string;
  income: number;
  expense: number;
  net: number;
  prevExpense: number;
  prevIncome?: number;
  debtExtra?: number;
  topCategories: { categoryId: string; amount: number; prev: number }[];
}

export interface Insight {
  id: string;
  status: Status;
  title: string;
  why: string;
  action: string;
  to: string;
}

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
export interface RulePreview {
  amount?: number | null;
  explanation?: string | null;
  estimate?: boolean;
  missing?: string | null;
  expression?: string | null;
  error?: string | null;
  errorPos?: number | null;
}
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
  /** the last day it may be paid; the limit still counts it on `dayOfMonth` */ payUntil?: number | null;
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
export interface ObligationsCalendar {
  months: { month: string; credit: number; installment: number; regular: number }[];
  income: number;
}
/** dti is null when the month has no usable income (no income, or far below the confirmed expected one). */
export interface DtiPoint {
  month: string;
  dti: number | null;
  debt?: number;
  income?: number;
  expectedIncome?: number | null;
  /** early loan repayments of the month: not in `debt` */ extra?: number;
  incomeSource?: "operations";
  status?: "ok" | "no_income" | "incomplete_income" | "check";
  payments?: number;
  /** The server's level of `dti` (services/dti), null without a ratio; the thresholds it uses. */
  level?: "ok" | "warn" | "risk" | null;
  okBelow?: number;
  riskFrom?: number;
}
/** Income, spending and own moves of the operations a list shows (GET /transactions/totals, same filters). */
export interface TxTotals {
  income: number;
  expense: number;
  own: number;
  unconverted: number;
  /** early loan repayments: not in expense */ debtExtra?: number;
}
/** Loans and instalments (GET /loans, services/loans): every figure is the server's, in tenge. */
export interface LoanPayment {
  transactionId: string;
  date: string;
  merchant: string;
  month: string;
  paid: number;
  planned: number;
  extra: number;
}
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
export interface LoanScheduleRow {
  n: number;
  month: string;
  date: string;
  payment: number;
  interest: number;
  principal: number;
  left: number;
}
export interface LoanPrepay {
  debtAtRepayment: number;
  paid: number;
  paymentBefore: number;
  paymentAfter: number;
  monthsBefore: number | null;
  monthsAfter: number | null;
  interestBefore: number;
  interestAfter: number;
  interestSaved: number;
}
export interface UnassignedLoanPayment {
  transactionId: string;
  date: string;
  merchant: string;
  amount: number;
  loans: string[];
}
export interface Loans {
  items: Loan[];
  debtLeft?: number | null;
  known: number;
  extraThisMonth: number;
  unassigned: UnassignedLoanPayment[];
}
export interface DtiPayment {
  id: string;
  date: string;
  merchant: string;
  amount: number;
}

export interface IncomeSource {
  kind?: IncomeKind;
  id: string;
  name: string;
  amount: number;
  dayOfMonth: number;
  /** arrives from this day to `dayOfMonth`; null = one day */ dayFrom?: number | null;
  confirmed: boolean;
  rejected?: boolean;
  currency?: Currency;
  rate?: number;
  /** Found in a statement (a proposal to confirm); absent or false = the user entered it. */
  detected?: boolean;
  /** Payout varies: cautious plans use amountMin (FR-29). */
  amountMin?: number | null;
  amountMax?: number | null;
  startsAt?: string | null;
  /** the month of the last payout */ endsAt?: string | null;
  /** 12 multipliers by calendar month; 0 = no payout that month */ season?: number[] | null;
  monthly?: Record<string, number> | null;
  /** Income operations the user linked to this payout, the newest first; `period` is the payout date. */
  receipts?: IncomeReceipt[];
}
export interface IncomeReceipt {
  transactionId: string;
  date: string;
  amount: number;
  currency: string;
  merchant: string;
  period: string;
}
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
export interface Asset {
  id: string;
  kind: AssetKind;
  name: string;
  value: number;
  valuedOn: string;
  producesIncome: boolean;
  monthlyIncome?: number | null;
  encumbered: boolean;
  debt?: number | null;
  equity: number;
}
export type AssetIn = Omit<Asset, "id" | "equity">;
export interface Capital {
  asOf: string;
  accounts: number | null;
  assets: number;
  liens: number;
  total: number | null;
}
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
    pShortfall: number;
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

export interface ResilienceComponent {
  key: string;
  name: string;
  status: Status;
  value: string;
  explain: string;
  action: string;
}
export interface Resilience extends Forecasted {
  score: number;
  pShortfall: number;
  runwayMonths: number;
  components: ResilienceComponent[];
}

export interface Shock {
  type: "fx" | "inflation" | "income" | "jobloss";
  value: number;
}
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
export interface ScenarioResult extends Forecasted {
  base: BalancePoint[];
  scenario: BalancePoint[];
  deltas: { label: string; base: string; scenario: string; status: Status }[];
}
export interface SavedScenario {
  id: string;
  name: string;
  shocks: Shock[];
  createdAt: string;
}

export interface MacroIndicator {
  code: string;
  name: string;
  value: string;
  change: string;
  trend: "up" | "down" | "flat";
  why: string;
  series: number[];
}
export interface PersonalInflation extends Forecasted {
  /** null = no spending to count from: never the national figure in its place. */
  personal: number | null;
  official: number;
  /** Which part of the spending is counted (0..1) and how much of it has no category (tiyn). */
  coverage: number;
  uncategorizedMinor: number;
  contributions: {
    category: string;
    categoryId: string;
    share: number;
    rate: number;
    pp: number;
  }[];
}
export interface CityPrice {
  item: string;
  unit: string;
  price: number;
  change: number | null;
  asOf?: string;
  source?: string;
}

export interface GoalContribution {
  id: string;
  date: string;
  amount: number;
  transactionId?: string | null;
  fromAccountId?: string | null;
  toAccountId?: string | null;
  note?: string | null;
}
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
}
/** backend services/sinking.py: `contribution` is what to put aside this month. */
export interface GoalFund {
  due: string;
  status: "saving" | "last_month" | "overdue" | "funded";
  contribution: number;
  monthsLeft: number;
}
export type GoalPatch = Partial<Pick<Goal, "name" | "target" | "monthly" | "deadline">> & {
  accountId?: string | null;
  why?: string | null;
  isReserve?: boolean;
};
export interface ContributionIn {
  amount: number;
  date: string;
  note?: string | null;
}
/** From the server's one owner (services/goals.outlook, SoT-013): the screen shows these fields, it does not compute them. */
export interface GoalProjection {
  goalId: string;
  /** Month the target is reached at the pace; null: the pace is 0, no date. */
  etaMonth: string | null;
  /** A month to reach the target by the deadline, rounded up to 1 000 ₸. */
  requiredMonthly: number;
  onTrack: boolean;
  /** actual: average real inflow of the last full months; planned: the monthly amount the user planned. */
  pace?: "actual" | "planned";
  paceMonthly?: number;
  actualMonthly?: number | null;
  actualMonths?: number;
  plannedMonthly?: number;
  monthsLeft?: number;
  left?: number;
  reached?: boolean;
}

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
  | "weekly";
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
export interface Notifications {
  items: AppNotification[];
  unread: number;
}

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

export interface PaydayHeavy {
  plannedId: string;
  name: string;
  due: string;
  total: number;
  saved: number;
  left: number;
  payouts: number;
  amount: number;
  asked: number;
  status: "full" | "partial" | "none";
}
export interface PaydayVariant {
  sharePct: number;
  saved: number;
  living: number;
  perDay: number;
  goals: { goalId: string; name: string; amount: number }[];
}
export type PaydayVariantName = "careful" | "usual" | "active";
/** «План на зарплату» (GET /assistant/plan): the money fields come with status ready and gap only. */
export interface PaydayPlan {
  status: "ready" | "gap" | "no_payout" | "no_needs" | "no_limit" | "off";
  applied: boolean;
  payout?: { date: string; amount: number } | null;
  available?: number | null;
  mandatory?: number | null;
  needs?: number | null;
  cushion?: number | null;
  free?: number | null;
  shortfall?: number | null;
  until?: string | null;
  days?: number | null;
  share?: {
    pct: number;
    reason: "history" | "stretch" | "cut" | "default";
    periods: number;
  } | null;
  heavy: PaydayHeavy[];
  variants: Partial<Record<PaydayVariantName, PaydayVariant>>;
}
export interface PaydayApply {
  lines: { type: "planned" | "goal"; id: number; amount: number }[];
  suggested: number;
}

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

export interface SplitItem {
  type: "tax" | "reserve" | "goal";
  id: string | null;
  name: string;
  amount: number;
  /** The allocation rule that put this sum aside: «name»: 3 % от поступления. Older confirmed splits have none. */
  rule?: string | null;
}
export interface DailyNeed {
  id: string;
  name: string;
  amount: number;
  period: "day" | "month";
  coveredBy: string | null;
  skipped: boolean;
  /** The same need for the other period, by the days of the current month. */
  perDay: number;
  perMonth: number;
}
export type DailyNeedIn = Pick<DailyNeed, "name" | "amount" | "period"> & {
  coveredBy?: string | null;
};
/** One server calculation for the overview; null = not computed because an input is unknown. */
export interface LiquidAccount {
  id: string;
  bank: string;
  name: string;
  kind: AccountKind | null;
  currency: string;
  amount: number;
  amountKzt: number;
}
/** The savings reserve: how many days the savings cover the essential expenses of a month with no income. */
export interface Reserve {
  days: number | null;
  savings: number | null;
  /** Part of the savings set aside for named payments: not counted in `days`. */
  earmarked?: number | null;
  /** Savings and deposits of goals: shown apart, not counted in `days`. */
  onGoals?: number | null;
  essentialMonth: number | null;
  targetDays: number;
  missingToTarget: number | null;
}
export interface LimitMessage {
  id: string;
  tag: string | null;
  title: string;
  text: string;
  /** `target` is an address inside the app: «payments#loans» (lib/nav-target.ts). */
  action: { label: string; target: string };
  disclaimer: string | null;
}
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
    odds?: { limitDaily: number; chance: number; confidence: number; delaysKnown: boolean; delaysVary: boolean } | null;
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
  };
  /** The three spending paces on top of the limit (server: services/spend_strategy.py, SoT-015); null = no limit. */
  strategies: SpendStrategies | null;
}
export type SpendStrategyId = "save" | "normal" | "max";
/** Everyday spending per day, needs included, over the limit's horizon. max >= normal >= save always. */
export interface SpendStrategies {
  chosen: SpendStrategyId | null;
  days: number;
  until: string;
  /** Days of the last `windowDays` the statements and operations cover; `lowData` below `enoughDays`. */
  historyDays: number;
  /** The history window and the "мало данных" threshold: system variables the admin sets (defaults 90 and 60). */
  windowDays: number;
  enoughDays: number;
  lowData: boolean;
  needsPerDay: number | null;
  /** Set aside over the horizon for the planned goal contributions: `max` keeps it. */
  goalReserve: number;
  items: SpendPreset[];
}
export interface SpendPreset {
  id: SpendStrategyId;
  /** null = no history and no stated needs. */
  daily: number | null;
  /** limit: the limit's arithmetic; history: the average of the window; stated: the daily needs; none: nothing to go by. */
  source: "limit" | "history" | "stated" | "none";
  /** The habit is above what the next pace up allows: cut to it. */
  capped: boolean;
  /** The nearest open goal: dates with the planned contribution (`baseEta`) and with `extraMonthly` on top. null = never. */
  goal: {
    id: string;
    name: string;
    baseEta: string | null;
    eta: string | null;
    monthsEarlier: number | null;
    extraMonthly: number;
  } | null;
}
export interface AllocationRule {
  name: string;
  kind: "tax" | "reserve" | "goals";
  mode: "percent" | "fixed";
  value: number;
}
export interface IncomeAllocations {
  proposals: {
    transactionId: string;
    date: string;
    name: string;
    amount: number;
    items: SplitItem[];
    left: number;
  }[];
  confirmed: { transactionId: string; items: SplitItem[] }[];
}

/** auto = computed; manual = the user's override; fallback = typed value used until it can be computed;
 * partial = only payments are known, not used in calculations. */
export type BasisSource = "auto" | "manual" | "fallback" | "partial" | "none";
export interface PlanBasis {
  month: string;
  days: number;
  asOf: string;
  essential: {
    value: number | null;
    auto: number | null;
    source: BasisSource;
    everydayKnown: boolean;
    manual: number | null;
    manualOn: string | null;
    items: {
      type: "payment" | "planned" | "need";
      name: string;
      amount: number;
      note: string;
      perDay: number | null;
      days: number | null;
    }[];
  };
  income: {
    value: number | null;
    auto: number | null;
    low: number | null;
    high: number | null;
    source: BasisSource;
    manual: number | null;
    manualOn: string | null;
    items: { name: string; amount: number; day: number }[];
  };
}

/** «Откуда это число»: what went into a figure (backend/app/explain). Amounts are in major units. */
export type ExplainRef = {
  type:
    | "account"
    | "obligation"
    | "income"
    | "planned"
    | "goal"
    | "transaction"
    | "need"
    | "setting"
    | "asset";
  id: string | null;
  date: string | null;
};
export interface ExplainItem {
  label: string;
  amount: number | null;
  date: string | null;
  note: string | null;
  ref: ExplainRef | null;
}
export interface ExplainInput {
  key: string;
  label: string;
  op: "plus" | "minus" | "info";
  unit: string;
  amount: number | null;
  text: string | null;
  note: string | null;
  date: string | null;
  ref: ExplainRef | null;
  items: ExplainItem[];
}
export interface ExplainStep {
  label: string;
  expr: string | null;
  unit: string;
  amount: number | null;
  text: string | null;
}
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
export interface StressCatalog {
  source: string;
  status: string;
  note: string;
  version: string;
  defaultsUsed: string[];
  skipped: { id: string; reason: string }[];
  scenarios: {
    id: string;
    title: string;
    description: string;
    needsVerification: string;
    effects: string[];
  }[];
}
export interface Before<T> {
  base: T;
  stress: T;
}
export interface IncomeBasis {
  confirmedLow: number | null;
  confirmedHigh: number | null;
  expectedMonthly: number;
  expected: {
    name: string;
    status: "expected" | "planned";
    probability: number;
    low: number;
    high: number;
    expectedValue: number;
    monthly: boolean;
    date: string | null;
  }[];
}
export interface StressRun {
  id: string;
  title: string;
  description: string;
  asOf: string;
  source: string;
  status: string;
  version: string;
  modelVersion: string;
  effects: string[];
  needsVerification: string;
  missing: string[];
  horizonMonths: number;
  draws: number;
  notes: string[];
  incomeBasis?: IncomeBasis;
  cushionMonths?: Before<number>;
  runwayMonths?: Before<number | null>;
  gapProbability?: Before<number>;
  limit?: Before<number | null>;
  level?: ReserveLevel;
}
/** The built-in catalogue of scenarios (backend/app/scenario_catalog). Prevalence is an expert estimate, never a probability. */
export type ScenarioKind = "opportunity" | "shock" | "decision" | "macro";
export type ImpactArea = "income" | "expense" | "liquidity" | "debt" | "assets" | "other";
export type Specialist = "legal" | "tax" | "financial";
export interface ScenarioItem {
  id: string;
  no: number;
  title: string;
  kind: ScenarioKind;
  categoryNo: number;
  requires: string[];
  conditions: string;
  impact: { area: ImpactArea; dir: "up" | "down" | "both" | null }[];
  impactText: string;
  prevalence: "mass" | "common" | "niche";
  prevalenceText: string;
  needsSpecialist: boolean;
  specialist: Specialist[];
  investment: boolean;
  overlaps: string[];
  hasCalc: boolean;
}
export interface ScenarioCatalog {
  version: number;
  prevalenceNote: string;
  categories: { no: number; title: string; note: string }[];
  tags: { id: string; label: string; auto: boolean }[];
  scenarios: ScenarioItem[];
}
export type Currency = "KZT" | "USD" | "EUR" | "RUB";
/** default and defaultReason come from the person's own data (never invented): the reason says where the number is from. */
export interface ScenarioParam {
  key: string;
  label: string;
  unit: "kzt" | "percent" | "months";
  min: number | null;
  max: number | null;
  required: boolean;
  hint: string | null;
  default?: number | null;
  defaultReason?: string | null;
}
export interface ScenarioChoices {
  currencies: Currency[];
  incomes: { id: string; name: string; currency: Currency; confirmed: boolean; monthly: number }[];
  accounts: {
    id: string;
    name: string;
    currency: Currency;
    kind: string;
    available: number | null;
    availableKzt: number;
    saving: boolean;
  }[];
}
export interface ScenarioCondition {
  tag: string;
  label: string;
  auto: boolean;
  met: boolean;
  reason: string | null;
}
export interface ScenarioDetail extends ScenarioItem {
  calc: {
    params: ScenarioParam[];
    assumptions: string[];
    scope?: ("income" | "account")[];
    money?: boolean;
    fx?: boolean;
  } | null;
  choices?: ScenarioChoices;
  applicability?: ScenarioCondition[];
}
/** What the person typed and chose for one scenario: the same body for a run and for a comparison. */
export interface ScenarioRequest {
  params: Record<string, number>;
  currency?: Currency;
  incomeId?: string;
  accountId?: string;
  tags?: string[];
}
export interface ScenarioRun extends StressRun {
  params: Record<string, number>;
  assumptions: string[];
  kind: ScenarioKind;
  needsSpecialist: boolean;
  specialist: Specialist[];
  investment: boolean;
  currency?: Currency;
  incomeName?: string | null;
  accountName?: string | null;
  applicability?: ScenarioCondition[];
}
export type TreeStatus = "plus" | "holds" | "gap";
export interface TreeNode {
  move: string | null;
  path: string[];
  status: TreeStatus;
  flow: number;
  gapMonth: number | null;
  endCash: number;
  children: TreeNode[];
}
export interface TreeMove {
  id: string;
  title: string;
  monthly: number;
  once: number;
  start: number;
  months: number | null;
  note: string;
  temporary: boolean;
  specialist: boolean;
  irreversible: boolean;
}
export interface DecisionTreeRequest {
  shockId: string;
  params: Record<string, number>;
  tags: string[];
  inputs: Record<string, number>;
  depth: number;
  path?: string[];
  starts: Record<string, number>;
}
export interface DecisionTree {
  asOf: string;
  shock: { id: string; title: string };
  missing: string[];
  horizonMonths: number;
  cash: number | null;
  moves: TreeMove[];
  waiting: { id: string; title: string; why: string; inputs: string[] }[];
  tree: TreeNode | null;
  best: string[];
  selected: {
    path: string[];
    status: TreeStatus;
    flow: number;
    shock: { from: number; to: number };
    steps: { id: string; start: number; earliest: number; end: number }[];
    money: { without: number[]; with: number[] };
    gapWithout: number | null;
    gapWith: number | null;
  } | null;
  assumptions: string[];
}
export type ScenarioMetrics = Pick<
  StressRun,
  "cushionMonths" | "runwayMonths" | "gapProbability" | "limit" | "level" | "missing"
>;
export interface ScenarioCompare extends StressRun {
  items: (ScenarioMetrics & {
    id: string;
    title: string;
    currency?: Currency;
    incomeName?: string | null;
    accountName?: string | null;
    params: Record<string, number>;
    effects: string[];
  })[];
  scenarios: {
    id: string;
    title: string;
    assumptions: string[];
    needsSpecialist: boolean;
    specialist: Specialist[];
    investment: boolean;
  }[];
}
/** The net foreign-currency position in tenge (GET /fx-position); the money fields are whole tenge. */
export interface FxPosition {
  [k: string]: unknown;
}
export type DebtStrategy = "minimum" | "avalanche" | "snowball";
export interface DebtPlanRow {
  id: string;
  name: string;
  closedMonth: number | null;
  closedDate: string | null;
  interest: number;
  paid: number;
  freedMonthly: number | null;
  limitGainDaily: number | null;
  cushionMonthsAfter: number | null;
}
export interface DebtPlanVariant {
  strategy: DebtStrategy;
  months: number | null;
  debtFreeDate: string | null;
  interest: number;
  paid: number;
  debts: DebtPlanRow[];
  never: string[];
  monthsSaved?: number | null;
  interestSaved?: number;
}
export interface DebtPlan {
  asOf: string;
  modelVersion: string;
  extra: number;
  skipped: { id: string; name: string; reason: string }[];
  debts: {
    id: string;
    name: string;
    balance: number;
    payment: number;
    rate: number | null;
    rateKnown: boolean;
    estimated: boolean;
  }[];
  plans: Partial<Record<DebtStrategy, DebtPlanVariant>>;
  notes: string[];
  cushionMonthsNow?: number | null;
  limitNow?: number | null;
  limitChangeNow?: number;
}
export interface AssetVariant {
  id: "sell" | "rent" | "gig";
  title: string;
  assumptions: string[];
  check: string[];
  oneOff: { low: number; high: number } | null;
  monthly: { low: number; high: number } | null;
  cushionMonthsAfter: number | null;
}
export interface AssetOptions {
  asOf: string;
  source: string;
  status: string;
  missing: string[];
  cushionMonthsNow: number | null;
  capMonths: number;
  assets: (AssetRow & { variants: AssetVariant[] })[];
  notes: string[];
}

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
export interface PathAward {
  id: string;
  label: string;
  xp: number;
}
export interface PathAction extends PathAward {
  done: boolean;
}
export interface PathSync extends PathState {
  new: PathAward[];
  newActions: PathAward[];
  levelUp: boolean;
}

/** Which days the imported statements cover (GET /coverage). Accounts kept by hand are not listed. */
export interface CoverageSpan {
  start: string;
  end: string;
  days: number;
}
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
export interface Assistant {
  questions: { id: string; text: string }[];
  model: boolean;
}
export interface AssistantAnswer {
  question: string;
  answer: string;
  source: "model" | "template";
  asOf: string;
}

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
export interface ChallengeChoice {
  category: string;
  name: string;
  usual: number;
  suggested: number;
}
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
export interface SubPlace {
  merchant: string;
  ops: number;
  amount: number;
}
export interface SubCard {
  category: string;
  name: string;
  monthly: number;
  firstChips: number;
  chips: SubChip[];
  places: SubPlace[];
}
export interface SubChoice {
  subId: string;
  level: number;
  ticket?: number | null;
}

/** «С чего начать экономить» (GET /savings-start); sums are in tenge. */
export interface SpendLimit {
  id: number;
  limit: number;
  spent: number;
}
export interface SavingsPlace {
  key: string;
  name: string;
  monthly: number;
  visits: number;
  average: number;
  share: number;
  keys: string[];
  byMonth: { month: string; amount: number }[];
  target: SpendLimit | null;
}
export interface SavingsCategory {
  id: string;
  name: string;
  monthly: number;
  share: number;
  target: SpendLimit | null;
}
export interface SavingsQuickWin {
  key: string;
  name: string;
  monthly: number;
  decision: "keep" | "cancel" | null;
  stillCharged: boolean;
}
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
export interface SiteState {
  announcement: string | null;
  maintenance: string | null;
  registration: string | null;
}

/** A remembered answer «statements of this card go to this account» (chosen by hand in an import). */
export interface StatementLink {
  id: string;
  bank: string;
  label: string;
  currency?: string | null;
  accountId: string;
  accountName: string;
}
