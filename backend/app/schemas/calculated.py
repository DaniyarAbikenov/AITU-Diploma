"""Answers the calculations build as plain dicts: the limit, the plan's basis, "where the number comes from", the bank
report, savings. The models describe them in the contract (`documented` in app/deps.py) and do not touch the answer;
tests/contract keeps the two equal."""
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.accounts import AccountKind
from app.schemas.assets import AssetOut
from app.schemas.common import Status
from app.schemas.income import IncomeKind
from app.schemas.obligations import ObligationKind


class MoneyPlanPlanPaymentOut(BaseModel):
    date: str
    name: str
    amount: float


class MoneyPlanPlanIncomingOut(BaseModel):
    date: str
    amount: float


class MoneyPlanPlanPaymentOrderOut(BaseModel):
    date: str
    name: str
    amount: float
    level: float
    covered: bool


class MoneyPlanPlanSkippedOut(BaseModel):
    name: str
    amount: float


class MoneyPlanPlanWindfallOut(BaseModel):
    id: str
    held: float
    include: bool


class MoneyPlanPlanLateOut(BaseModel):
    id: str
    name: str
    date: str
    amount: float


class MoneyPlanPlanOddsOut(BaseModel):
    limitDaily: float
    chance: float
    confidence: float
    delaysKnown: bool
    delaysVary: bool


class LimitMessageActionOut(BaseModel):
    label: str
    target: str


class LimitMessageOut(BaseModel):
    id: str
    tag: str | None
    title: str
    text: str
    action: LimitMessageActionOut = Field(description="target is an address inside the app: «payments#loans» (lib/nav-target.ts).")
    disclaimer: str | None


class MoneyPlanPlanOut(BaseModel):
    days: float
    until: str
    horizon: Literal["income", "fixed"] = Field(description="To the day before the nearest confirmed payout, or a fixed number of days when none is ahead.")
    committed: float
    needs: float
    safeDaily: float
    deficit: float
    incoming: list[MoneyPlanPlanIncomingOut] = Field(description="Planned one-off incomes inside the horizon that are not received yet: the limit counts each from the day after its date, so it rests on money that has not arrived.")
    tightDay: int = Field(description="The day of the horizon (1 = today) whose money per day fixes the limit; the limit is tightLeft ÷ tightDay rounded down to a whole tenge, 0 when that is negative.")
    tightLeft: float = Field(description="The money left on that day after the payments, the needs and the planned income up to it.")
    tightPayments: float = Field(description="Payments due up to that day: balance − tightPayments − tightNeeds + tightIncome = tightLeft.")
    tightNeeds: float = Field(description="The needs of the days up to it.")
    tightIncome: float = Field(description="Planned income spendable by that day (an income counts from the day after its date).")
    limitDaily: float = Field(description="The whole daily budget, everyday needs included; freeDaily (= safeDaily) is what is left over the needs.")
    freeDaily: float
    payments: list[MoneyPlanPlanPaymentOut] | None = Field(default=None, description="The confirmed payments inside the horizon, by date: they add up to committed.")
    mode: Literal["normal", "needs", "survival"] = Field(description="The server picks the mode: \"needs\" = the money covers the needs but not every payment, \"survival\" = not even the needs. The screen never works it out.")
    needsDaily: float
    needsSource: Literal["stated", "history", "minimum", "payments"] = Field(description="Where the needs come from; \"minimum\" is the subsistence minimum, \"payments\" = food is kept as a payment.")
    deficitDate: str | None
    runwayDays: float | None = Field(description="Full days the money lasts with no income; null = past the next payout (or further than half a year).")
    paymentsCover: float = Field(description="How much of committed the money left after the needs covers.")
    paymentOrder: list[MoneyPlanPlanPaymentOrderOut] = Field(description="The payments in the order the money covers them.")
    skipped: list[MoneyPlanPlanSkippedOut] | None = Field(default=None, description="Payments by choice (a debt to a person) the money does not reach: not in committed.")
    dependents: float | None = Field(default=None, description="People counted in the needs on top of the user: only with the subsistence minimum.")
    windfall: MoneyPlanPlanWindfallOut | None = Field(default=None, description="A big one-off income: how much of it waits outside the limit, and whether the user took all of it in.")
    late: list[MoneyPlanPlanLateOut] | None = Field(default=None, description="Payouts that did not come on their day: the user is asked, the limit waits for the next one as usual.")
    odds: MoneyPlanPlanOddsOut | None = Field(default=None, description="The limit with a probability, an experiment next to the simple one: chance is the share of futures where the simple limit lasts to the next payout; delaysKnown = every awaited payout has enough history behind its delay.")
    tags: list[str] = Field(description="They choose words, never figures.")
    message: LimitMessageOut | None = Field(description="The one message of the limit with one next step, worded by the server (limit_messages.json). tag is null for the plain message of the mode.")


class LiquidAccountOut(BaseModel):
    """One server calculation for the overview; null = not computed because an input is unknown."""
    id: str
    bank: str
    name: str
    kind: AccountKind | None
    currency: str
    amount: float
    amountKzt: float


class MoneyPlanProtectedItemOut(BaseModel):
    name: str
    amount: float


class ReserveOut(BaseModel):
    """The savings reserve: how many days the savings cover the essential expenses of a month with no income."""
    days: float | None
    savings: float | None
    earmarked: float | None = Field(default=None, description="Part of the savings set aside for named payments: not counted in days.")
    onGoals: float | None = Field(default=None, description="Savings and deposits of goals: shown apart, not counted in days.")
    essentialMonth: float | None
    targetDays: float
    missingToTarget: float | None


class MoneyPlanAccountsOut(BaseModel):
    reserve: ReserveOut
    savings: float | None
    total: float | None
    onGoalAccounts: float
    frozen: float
    reserveDays: float | None
    reserveDaysWithEarly: float | None


class MoneyPlanExpectedItemOut(BaseModel):
    type: Literal["due", "regular", "planned"]
    id: str
    name: str
    date: str
    amount: float


class MoneyPlanExpectedOut(BaseModel):
    deficit: float
    items: list[MoneyPlanExpectedItemOut]


class DailyNeedOut(BaseModel):
    id: str
    name: str
    amount: float
    period: Literal["day", "month"]
    coveredBy: str | None
    skipped: bool
    perDay: float = Field(description="The same need for the other period, by the days of the current month.")
    perMonth: float


class MoneyPlanWeekOut(BaseModel):
    date: str
    amount: float


class MoneyPlanEverydayOut(BaseModel):
    perDay: float
    total: float
    days: float
    calendarDays: float
    from_: str = Field(alias="from")
    to: str
    lastOperation: str | None
    foreign: float
    unconverted: float


class SplitItemOut(BaseModel):
    type: Literal["tax", "reserve", "goal"]
    id: str | None
    name: str
    amount: float
    rule: str | None = Field(default=None, description="The allocation rule that put this sum aside: «name»: 3 % от поступления. Older confirmed splits have none.")


class MoneyPlanSetAsideOut(BaseModel):
    amount: float | None
    free: float | None
    missing: list[Literal["accounts", "needs", "income"]]
    items: list[SplitItemOut]
    days: float
    hasTargets: bool
    strategy: Literal["save", "normal", "max"] | None = Field(default=None, description="The picked pace the suggestion is computed for; null = at the usual needs.")


class SpendPresetGoalOut(BaseModel):
    id: str
    name: str
    baseEta: str | None
    eta: str | None
    monthsEarlier: float | None
    extraMonthly: float


class SpendPresetOut(BaseModel):
    id: Literal["save", "normal", "max"]
    daily: float | None = Field(description="null = no history and no stated needs.")
    source: Literal["limit", "history", "stated", "none"] = Field(description="limit: the limit's arithmetic; history: the average of the window; stated: the daily needs; none: nothing to go by.")
    capped: bool = Field(description="The habit is above what the next pace up allows: cut to it.")
    setAside: float | None = Field(default=None, description="The month's suggestion to set aside if the person spends at this pace; null = not computed (needs, income or accounts missing).")
    setAsideItems: list[SplitItemOut] = Field(default_factory=list)
    goal: SpendPresetGoalOut | None = Field(description="The nearest open goal: dates with the planned contribution (baseEta) and with extraMonthly on top. null = never.")


class SpendStrategiesOut(BaseModel):
    """Everyday spending per day, needs included, over the limit's horizon. max >= normal >= save always."""
    chosen: Literal["save", "normal", "max"] | None
    days: float
    until: str
    historyDays: float = Field(description="Days of the last windowDays the statements and operations cover; lowData below enoughDays.")
    windowDays: float = Field(description="The history window and the \"мало данных\" threshold: system variables the admin sets (defaults 90 and 60).")
    enoughDays: float
    lowData: bool
    needsPerDay: float | None
    goalReserve: float = Field(description="Set aside over the horizon for the planned goal contributions: max keeps it.")
    items: list[SpendPresetOut]


class MoneyPlanOut(BaseModel):
    asOf: str
    liquid: float | None
    liquidForeign: float
    protected: float
    plan: MoneyPlanPlanOut | None
    liquidAccounts: list[LiquidAccountOut] = Field(description="The accounts behind liquid: the available part of each, their tenge add up to it.")
    protectedItems: list[MoneyPlanProtectedItemOut] = Field(description="What protected is made of; the amounts add up to it.")
    accounts: MoneyPlanAccountsOut = Field(description="Money of the accounts as the overview shows it (the server counts it; null = nothing to count).")
    expected: MoneyPlanExpectedOut | None = Field(description="Forecast money inside the limit's horizon that is not confirmed; deficit is the shortage if it arrived. Used for wording only: plan never counts it. \"due\" is a confirmed payout of today or the last days with no income operation yet.")
    needs: list[DailyNeedOut]
    needToday: float | None
    week: list[MoneyPlanWeekOut] | None = Field(default=None, description="Everyday spending of the seven days that end with the latest operation; null without operations.")
    suggestedDaily: float | None
    everyday: MoneyPlanEverydayOut | None = Field(description="Fact of this month: average everyday spending per day covered by statements.")
    everydayKnown: bool
    setAside: MoneyPlanSetAsideOut
    strategies: SpendStrategiesOut | None = Field(description="The three spending paces on top of the limit (server: services/spend_strategy.py, SoT-015); null = no limit.")


class PlanBasisEssentialItemOut(BaseModel):
    type: Literal["payment", "planned", "need"]
    name: str
    amount: float
    note: str
    perDay: float | None
    days: float | None


class PlanBasisEssentialOut(BaseModel):
    value: float | None
    auto: float | None
    source: Literal["auto", "manual", "fallback", "partial", "none"]
    everydayKnown: bool
    manual: float | None
    manualOn: str | None
    items: list[PlanBasisEssentialItemOut]


class PlanBasisIncomeItemOut(BaseModel):
    name: str
    amount: float
    day: float


class PlanBasisIncomeOut(BaseModel):
    value: float | None
    auto: float | None
    low: float | None
    high: float | None
    source: Literal["auto", "manual", "fallback", "partial", "none"]
    manual: float | None
    manualOn: str | None
    items: list[PlanBasisIncomeItemOut]


class PlanBasisOut(BaseModel):
    month: str
    days: float
    asOf: str
    essential: PlanBasisEssentialOut
    income: PlanBasisIncomeOut


class AllocationRuleOut(BaseModel):
    name: str
    kind: Literal["tax", "reserve", "goals"]
    mode: Literal["percent", "fixed"]
    value: float


class IncomeAllocationsProposalOut(BaseModel):
    transactionId: str
    date: str
    name: str
    amount: float
    items: list[SplitItemOut]
    left: float


class IncomeAllocationsConfirmedOut(BaseModel):
    transactionId: str
    items: list[SplitItemOut]


class IncomeAllocationsOut(BaseModel):
    proposals: list[IncomeAllocationsProposalOut]
    confirmed: list[IncomeAllocationsConfirmedOut]


class ExplainRefOut(BaseModel):
    """«Откуда это число»: what went into a figure (backend/app/explain). Amounts are in major units."""
    type: Literal["account", "obligation", "income", "planned", "goal", "transaction", "need", "setting", "asset"]
    id: str | None
    date: str | None


class ExplainItemOut(BaseModel):
    label: str
    amount: float | None
    date: str | None
    note: str | None
    ref: ExplainRefOut | None


class ExplainInputOut(BaseModel):
    key: str
    label: str
    op: Literal["plus", "minus", "info"]
    unit: str
    amount: float | None
    text: str | None
    note: str | None
    date: str | None
    ref: ExplainRefOut | None
    items: list[ExplainItemOut]


class ExplainStepOut(BaseModel):
    label: str
    expr: str | None
    unit: str
    amount: float | None
    text: str | None


class ExplainOut(BaseModel):
    id: str
    title: str
    summary: str
    unit: Literal["money", "days", "months", "points", "percent"]
    currency: str
    value: float | None
    subject: str | None
    missing: list[str]
    how: list[str]
    asOf: str
    modelVersion: str
    calcVersion: str
    formula: str
    sources: list[str]
    inputs: list[ExplainInputOut]
    steps: list[ExplainStepOut]
    notes: list[str]
    log: dict | None = Field(default=None, description="Calculation log: only with ?log=1 and only outside production (lib/calc-log.ts).")


class BankReportResilienceComponentOut(BaseModel):
    name: str
    status: Status
    value: str


class BankReportResilienceOut(BaseModel):
    score: float
    pShortfall: float | None = None  # by real spending; None under 90 days of history (ADR-0003)
    pShortfallPlan: float | None = None  # by the stated daily needs; None when none are stated
    runwayMonths: float
    components: list[BankReportResilienceComponentOut]


class BankReportIncomeItemOut(BaseModel):
    name: str
    kind: IncomeKind
    amount: float
    amountMin: float | None
    amountMax: float | None
    dayOfMonth: float


class BankReportIncomeOut(BaseModel):
    items: list[BankReportIncomeItemOut]
    monthly: float | None
    monthlyLow: float | None


class BankReportObligationsItemOut(BaseModel):
    name: str
    kind: ObligationKind
    amount: float
    debtLeft: float | None


class BankReportObligationsOut(BaseModel):
    items: list[BankReportObligationsItemOut]
    monthly: float | None
    debtLeft: float | None


class BankReportCapitalAccountOut(BaseModel):
    bank: str
    name: str
    kind: AccountKind | None
    balance: float | None
    asOf: str | None


class BankReportCapitalOut(BaseModel):
    accounts: list[BankReportCapitalAccountOut]
    assets: list[AssetOut]
    accountsTotal: float | None
    assetsTotal: float | None
    liens: float | None
    total: float | None


class BankReportOut(BaseModel):
    asOf: str
    generatedOn: str
    name: str
    modelVersion: str
    sections: list[Literal["resilience", "income", "obligations", "capital"]]
    dataThrough: str | None
    currency: Literal["KZT"]
    resilience: BankReportResilienceOut | None = None
    income: BankReportIncomeOut | None = None
    obligations: BankReportObligationsOut | None = None
    capital: BankReportCapitalOut | None = None


class InsightSettingsThresholdOut(BaseModel):
    key: str
    label: str
    unit: Literal["money", "share", "days", "months"]
    value: float
    default: float
    isDefault: bool


class InsightSettingsSensitiveOut(BaseModel):
    id: str
    title: str
    enabled: bool


class InsightSettingsReminderOut(BaseModel):
    id: str
    title: str
    enabled: bool


class InsightSettingsOut(BaseModel):
    thresholds: list[InsightSettingsThresholdOut]
    sensitive: list[InsightSettingsSensitiveOut]
    reminders: list[InsightSettingsReminderOut] | None = Field(default=None, description="Reminders: on by default, the user can turn them off.")


class SavingsStartPotentialLineOut(BaseModel):
    name: str
    monthly: float
    part: float
    basis: str | None = Field(default=None, description="calm (to the person's own calm month), share (a fixed share, too little history) or subscription.")
    calm: float | None = Field(default=None, description="The calm month of the place, per month; only for basis calm.")
    visits: float | None = Field(default=None, description="About how many fewer visits `part` is at the usual check; only for basis calm.")


class SavingsPlaceByMonthOut(BaseModel):
    month: str
    amount: float


class SpendLimitOut(BaseModel):
    """«С чего начать экономить» (GET /savings-start); sums are in tenge."""
    id: float
    limit: float
    spent: float


class SavingsPlaceOut(BaseModel):
    key: str
    name: str
    monthly: float
    visits: float
    average: float
    calm: float | None = Field(default=None, description="The calm month of the place (lower quartile of the last full months); None with too little history.")
    share: float
    keys: list[str]
    byMonth: list[SavingsPlaceByMonthOut]
    target: SpendLimitOut | None


class SavingsCategoryOut(BaseModel):
    id: str
    name: str
    monthly: float
    share: float
    target: SpendLimitOut | None


class SubscriptionPerkOut(BaseModel):
    """A cheaper or free way to keep a service, read off its own page (data/subscription_perks.json)."""
    id: str
    service: str
    condition: str = Field(description="Who the page says it is for; shown with the offer, never assumed true.")
    text: str
    url: str
    pageIs: str
    checkedOn: str


class SavingsQuickWinOut(BaseModel):
    key: str
    name: str
    monthly: float
    decision: Literal["keep", "cancel"] | None
    stillCharged: bool
    perk: SubscriptionPerkOut | None = None


class SavingsStartGroupOut(BaseModel):
    id: float
    label: str
    keys: list[str]
    monthly: float
    target: SpendLimitOut | None


class SavingsStartCoffeeSuggestionOut(BaseModel):
    label: str
    keys: list[str]
    monthly: float


class SavingsStepOut(BaseModel):
    id: str
    kind: Literal["place", "subs", "group", "weekly"]
    ref: str | None
    name: str | None
    visits: float | None
    amount: float | None
    suggested: float | None
    keys: list[str] | None = None
    xp: float
    index: float
    total: float


class SavingsStartDoneOut(BaseModel):
    id: str
    kind: Literal["place", "subs", "group", "weekly"]
    name: str | None


class SavingsStartOut(BaseModel):
    potential: float | None
    months: float
    cutShare: float
    potentialLines: list[SavingsStartPotentialLineOut]
    places: list[SavingsPlaceOut]
    categories: list[SavingsCategoryOut]
    quickWins: list[SavingsQuickWinOut]
    groups: list[SavingsStartGroupOut]
    coffeeSuggestion: SavingsStartCoffeeSuggestionOut | None
    uncoveredShare: float
    step: SavingsStepOut | None
    done: list[SavingsStartDoneOut]
    weekly: bool


class XpOut(BaseModel):
    xp: int


class GroupIdOut(BaseModel):
    id: int


class SpendCheckOut(BaseModel):
    """«Могу ли я потратить»: one purchase today against the limit. The server decides; the screen only words it."""
    asOf: str
    amount: float
    verdict: Literal["yes", "no"] = Field(description="\"no\" when the purchase makes a shortage, makes it larger, or makes the mode worse.")
    mode: Literal["normal", "needs", "survival"]
    modeAfter: Literal["normal", "needs", "survival"]
    limitBefore: float
    limitAfter: float
    deficitBefore: float
    deficitAfter: float
    deficitDate: str | None = Field(description="The first day the money runs out with the purchase; null when it lasts.")
    until: str
    days: int
    maxToday: float = Field(description="The most that can be spent today without a shortage (0 when there is one already).")


class CustomReportRowOut(BaseModel):
    key: str
    name: str
    values: list[float] = Field(description="One value per bucket, in the order of `buckets`.")
    total: float


class CustomReportOut(BaseModel):
    """«Свой отчёт»: tenge, or a count of operations when measure is `count`."""
    from_: str = Field(alias="from")
    to: str
    measure: Literal["expense", "income", "count"]
    group: Literal["category", "merchant", "account"]
    split: Literal["month", "week"]
    buckets: list[str] = Field(description="YYYY-MM for months, the Monday's date for weeks.")
    rows: list[CustomReportRowOut]
    totals: list[float]
    total: float
    asOf: str
