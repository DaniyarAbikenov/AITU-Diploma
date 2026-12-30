"""One consistent snapshot of a user's data for the signal evaluators: same as_of, perimeter and entities for all."""
import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from functools import cached_property

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import calclog
from app.core.config import as_of as app_today
from app.core.money import to_major, to_minor
from app.domain import safe_to_spend as sts_svc
from app.domain.months import add_months, month_key
from app.models import (
    Account,
    AccountCheckpoint,
    DailyNeed,
    Goal,
    ImportBatch,
    IncomeAllocation,
    IncomeSource,
    Obligation,
    PlannedPayment,
    SalarySplit,
    Transaction,
    User,
)
from app.services import accounts as acc_svc
from app.services import basis as basis_svc
from app.services import fx, matching, sinking
from app.services import plan_money as pm
from app.services import rules as rule_svc

HISTORY_DAYS = 120


@dataclass(frozen=True)
class GoalView:
    """A goal read for signals and explanations. `saved_minor` is what the goal has now (the account balance for a
    linked goal), `recorded_minor` is the stored amount (initial + contributions, or the snapshot)."""
    id: int
    user_id: int
    name: str
    target_minor: int
    saved_minor: int
    monthly_minor: int
    deadline: str
    recorded_minor: int
    account_id: int | None = None
    account: object | None = None
    balance_as_of: str | None = None
    outlook: object | None = None  # services/goals.Outlook: pace, date and monthly amount, the same as /goals (SoT-013)
    is_reserve: bool = False  # the goal is the user's own calm reserve: its account stays in «Запас спокойствия»


@dataclass
class Snapshot:
    db: Session
    user: User
    as_of: date = None  # defaults to today of the user

    def __post_init__(self):
        self.as_of = self.as_of or app_today(self.user)

    @cached_property
    def th(self):
        from app.insights.settings import for_user

        return for_user(self.user.insight_settings)

    @property
    def id(self) -> str:
        return f"u{self.user.id}@{self.as_of.isoformat()}"

    @property
    def month(self) -> str:
        return month_key(self.as_of)

    # ---- entities
    @cached_property
    def accounts(self) -> list[Account]:
        return list(self.db.scalars(select(Account).where(Account.user_id == self.user.id).order_by(Account.id)))

    @cached_property
    def account_views(self) -> dict[int, object]:
        return {a.id: acc_svc.account_out(self.db, a) for a in self.accounts}

    @cached_property
    def usable_accounts(self) -> list[Account]:
        """Confirmed, typed accounts with a known balance and a tenge rate (same rule as the overview)."""
        out = []
        for a in self.accounts:
            v = self.account_views[a.id]
            if a.confirmed and a.kind and v.balanceKnown and v.currentBalanceKzt is not None:
                out.append(a)
        return out

    @cached_property
    def goal_account_ids(self) -> set[int]:
        return acc_svc.goal_account_ids(self.db, self.user.id)

    def kzt_minor(self, amount_minor: int, currency: str) -> int | None:
        return fx.now_kzt(self.db, amount_minor, currency)

    def available_kzt_minor(self, a: Account) -> int:
        v = self.account_views[a.id]
        return to_minor(v.availableKzt if v.availableKzt is not None else v.currentBalanceKzt)

    @cached_property
    def checkpoints(self) -> dict[int, AccountCheckpoint | None]:
        return {a.id: acc_svc.latest_checkpoint(self.db, a) for a in self.accounts}

    @cached_property
    def batches(self) -> list[ImportBatch]:
        return list(self.db.scalars(select(ImportBatch).where(ImportBatch.user_id == self.user.id)))

    @cached_property
    def transactions(self) -> list[Transaction]:
        """Operations of the last HISTORY_DAYS days (cancelled ones excluded)."""
        start = self.as_of - timedelta(days=HISTORY_DAYS)
        return list(self.db.scalars(select(Transaction).where(
            Transaction.user_id == self.user.id, Transaction.voided.is_(False), acc_svc.eff_date >= start,
            acc_svc.eff_date <= self.as_of)))

    @cached_property
    def obligations(self) -> list[Obligation]:
        return list(self.db.scalars(select(Obligation).where(Obligation.user_id == self.user.id,
                                                             Obligation.rejected.is_(False))))

    @cached_property
    def incomes(self) -> list[IncomeSource]:
        return list(self.db.scalars(select(IncomeSource).where(IncomeSource.user_id == self.user.id,
                                                               IncomeSource.rejected.is_(False))))

    @property
    def confirmed_incomes(self) -> list[IncomeSource]:
        """Confirmed payouts that have not ended."""
        return [i for i in self.incomes if i.confirmed and (i.ends_at is None or i.ends_at >= self.month)]

    @cached_property
    def pay_days(self) -> list[int]:
        """The days of the confirmed payouts whose next date brings money (not ended, not a month off)."""
        start = self.as_of + timedelta(days=1)
        return [i.day_of_month for i in self.counted_incomes if i.pays_in(month_key(sts_svc.next_monthly(start, i.day_of_month)))]

    @cached_property
    def counted_incomes(self) -> list[IncomeSource]:
        """The confirmed payouts the limit waits for: without alimony that did not come two months in a row. A payout
        that did not come last time stays: the user is asked about it (services/money_plan.late_payouts)."""
        out = {i.id for i in self.unproven_alimony}
        return [i for i in self.confirmed_incomes if i.id not in out]

    @cached_property
    def unproven_alimony(self) -> list[IncomeSource]:
        from app.services import money_plan

        return money_plan.unproven_alimony(self) if self.confirmed_incomes else []

    @cached_property
    def late_incomes(self) -> list[tuple]:
        from app.services import money_plan

        return money_plan.late_payouts(self) if self.confirmed_incomes else []

    @cached_property
    def delayed_payouts(self) -> list[tuple]:
        from app.services import money_plan

        return money_plan.delayed_payouts(self) if self.confirmed_incomes else []

    @property
    def delayed_days(self) -> frozenset[date]:
        """New dates of delayed payouts: the limit's horizon may end at one of them."""
        return frozenset(d for _, d in self.delayed_payouts)

    @cached_property
    def planned_income(self) -> dict[date, int]:
        """Planned one-off incomes still to come (not paid, after today): the day the money is due (the end of its
        window) -> what is left of it in tiyn. The person planned them, so the limit counts them from the day after (for
        example a bonus instead of a salary that is switched off); they do not move its horizon."""
        out: dict[date, int] = {}
        for p in self.planned:
            d = p.due_to or p.due_on
            if p.direction == "income" and d > self.as_of and (left := self.planned_sure_minor(p)) > 0:
                out[d] = out.get(d, 0) + left
        return out

    @cached_property
    def limit_settings(self) -> dict[str, float]:
        from app.services import limit_inputs

        return limit_inputs.settings(self.db)

    @cached_property
    def limit_needs(self):
        """The needs a day the limit takes off and where they come from (services/limit_inputs.needs)."""
        from app.services import limit_inputs

        return limit_inputs.needs(self)

    def limit_need_on(self, day: date) -> Fraction:
        return self.need_on(day) if self.needs else self.limit_needs.per_day

    @cached_property
    def no_income_days(self) -> int:
        from app.services import limit_inputs

        return limit_inputs.no_income_days(self)

    @cached_property
    def settled_payouts(self) -> frozenset[date]:
        """Payout dates after today whose money the user has already linked an operation to (it came early): the
        limit's horizon and the plan run to the payout after them, and the money is not counted twice."""
        from app.services import income_links, money_plan

        linked = frozenset(r.link.period for r in income_links.receipts(self.db, self.user)
                           if r.link.period > self.as_of and r.income.confirmed)
        return linked | money_plan.arrived_early(self)

    @cached_property
    def planned(self) -> list[PlannedPayment]:
        return list(self.db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == self.user.id,
                                                                 PlannedPayment.cancelled.is_(False))))

    @cached_property
    def goals(self) -> list["GoalView"]:
        """Goals as the screen shows them: a goal linked to an account has saved = that account's balance."""
        from app.services import goals as goal_svc

        out = []
        for g in self.db.scalars(select(Goal).where(Goal.user_id == self.user.id).order_by(Goal.id)):
            lk = goal_svc.linked(self.db, g, self.as_of)
            known = lk is not None and lk.balance_minor is not None
            o = goal_svc.outlook(self.db, g, self.as_of, lk=lk)
            out.append(GoalView(id=g.id, user_id=g.user_id, name=g.name, target_minor=g.target_minor,
                                saved_minor=o.saved_minor, monthly_minor=g.monthly_minor, outlook=o,
                                deadline=g.deadline, recorded_minor=g.saved_minor,
                                account_id=lk.account.id if lk is not None else None,
                                account=lk.account if lk is not None else None,
                                balance_as_of=lk.as_of if known else None, is_reserve=bool(g.is_reserve)))
        return out

    def rule_amount_minor(self, target_type: str, target_id: int, month: str) -> int | None:
        c = rule_svc.compute(self.db, self.user, target_type, target_id, month, self.as_of)
        return None if c is None or c.amount is None else int(c.amount * 100)

    def planned_amount_minor(self, p: PlannedPayment) -> int:
        from app.services.planned import out

        return fx.kzt(self.db, to_minor(out(self.db, p).amount), p.currency)

    def planned_sure_minor(self, p: PlannedPayment) -> int:
        """What of a planned income is certain and still to come, in tenge: the part the person said comes for sure, less
        what has already come. Only this goes into the limit; the rest of the amount is only expected."""
        from app.services.planned import out

        paid = fx.kzt(self.db, to_minor(out(self.db, p).paid), p.currency)
        return max(0, fx.kzt(self.db, p.min_minor or 0, p.currency) - paid)

    def planned_left_minor(self, p: PlannedPayment) -> int:
        from app.services.planned import out

        return fx.kzt(self.db, to_minor(out(self.db, p).left), p.currency)

    def amount(self, t: Transaction) -> int:
        return t.user_amount_minor if t.user_amount_minor is not None else t.amount_minor

    def day(self, t: Transaction):
        return t.user_booked_on or t.booked_on

    def is_own_transfer(self, t: Transaction) -> bool:
        return not t.savings_topup and (t.user_kind == "transfer_own" or (t.user_kind is None and t.internal))

    def tenge(self, t: Transaction) -> int | None:
        """The operation's amount in tenge at the rate of its day; None when its currency has no rate at all."""
        from app.services import analytics

        return analytics.in_tenge(self.db, self.amount(t), t.currency, self.day(t))

    def cashflow_any(self, start, end) -> list[Transaction]:
        """Income and spending operations in [start, end] in every currency (read amounts with `tenge`)."""
        return [t for t in self.transactions if start <= self.day(t) <= end and not self.is_own_transfer(t)]

    def income_minor(self, start, end) -> int:
        """Earned income of the days in tenge, every currency at the rate of its day (services/analytics)."""
        from app.services import analytics

        total = 0
        for t in self.transactions:
            if start <= self.day(t) <= end and not self.is_own_transfer(t) and not t.voided \
                    and analytics.is_received_income(t.user_kind, t.category_id, self.amount(t)):
                total += analytics.in_tenge(self.db, self.amount(t), t.currency, self.day(t)) or 0
        return total

    def spent(self, t: Transaction) -> int | None:
        """What the operation adds to spending in tenge, by the rule of the month totals (services/analytics): positive
        for an expense, negative for a refund, 0 for income; None when its currency has no rate at all."""
        from app.services import analytics

        v = self.tenge(t)
        return None if v is None else analytics.spending(t.user_kind, v, t.savings_topup, self.debt_extra.get(t.id, 0))

    @cached_property
    def debt_extra(self) -> dict[int, int]:
        """Transaction id -> its early loan repayment part in tenge minor (services/analytics.debt_extra)."""
        from app.services import analytics

        return analytics.debt_extra(self.db, self.user)

    @cached_property
    def essential(self) -> basis_svc.Essential:
        return basis_svc.essential(self)

    @property
    def essential_minor(self) -> int | None:
        """All essential expenses of the month, dated payments included; None while unknown (never zero)."""
        return self.essential.value_minor

    @property
    def living_minor(self) -> int | None:
        """The everyday part of essential expenses: what is not a dated payment."""
        return self.essential.living_minor

    def living_between(self, start: date, end: date) -> int:
        """Everyday essential spending on the days start..end inclusive."""
        return round(sum((basis_svc.living_on(self, self.essential, start + timedelta(days=i))
                          for i in range((end - start).days + 1)), Fraction(0)))

    @cached_property
    def income_floor_minor(self) -> int | None:
        """Cautious monthly income: the lower bound of each confirmed payout (FR-29), None when none is confirmed."""
        inc = self.confirmed_incomes
        return sum(pm.inc_low(self.db, i, self.month) for i in inc) if inc else None

    def obligation_month_minor(self, o: Obligation, month: str) -> int:
        r = self.rule_amount_minor("obligation", o.id, month)
        return pm.ob_minor(self.db, o, month) if r is None else r

    @cached_property
    def paid_links(self) -> list[matching.Paid]:
        return matching.paid_links(self.db, self.user)

    @cached_property
    def _paid_by_month(self) -> dict[int, dict[str, int]]:
        return matching.paid_by_month(self.db, self.user)

    def obligation_paid_minor(self, o: Obligation, month: str) -> int:
        return self._paid_by_month.get(o.id, {}).get(month, 0)

    @cached_property
    def _marked(self) -> dict[int, set[str]]:
        return matching.marked_months(self.db, self.user)

    def obligation_marked(self, o: Obligation, month: str) -> bool:
        return month in self._marked.get(o.id, ())

    def obligation_settled(self, o: Obligation, month: str) -> bool:
        """Marked as paid by the user, or covered by linked operations."""
        return self.obligation_marked(o, month) or bool(
            self.obligation_paid_minor(o, month) and not self.obligation_left_minor(o, month))

    def obligation_left_minor(self, o: Obligation, month: str) -> int:
        """What is still to be paid this month: linked operations reduce it, the user's mark closes it."""
        if self.obligation_marked(o, month):
            return 0
        return matching.left_minor(self.obligation_month_minor(o, month), self.obligation_paid_minor(o, month))

    @cached_property
    def obligations_month_minor(self) -> int:
        return sum(self.obligation_month_minor(o, self.month) for o in self.obligations
                   if o.confirmed and o.active_in(self.month))

    @cached_property
    def savings_plan_minor(self) -> int:
        return sum(g.monthly_minor for g in self.goals if g.saved_minor < g.target_minor)

    @cached_property
    def reserve_goal_account_ids(self) -> set[int]:
        """Accounts of goals the user marked «это моя подушка»: that money is the calm reserve, not a goal's."""
        return {g.account_id for g in self.goals if g.is_reserve and g.account_id is not None}

    @cached_property
    def reserve_accounts(self) -> list[Account]:
        """Savings and deposits that make the calm reserve: all of them except the accounts of goals (money for a goal is
        spoken for), unless the goal itself is marked as the reserve."""
        return [a for a in self.usable_accounts if acc_svc.is_saving(a)
                and (not acc_svc.for_goal(a, self.goal_account_ids) or a.id in self.reserve_goal_account_ids)]

    @cached_property
    def savings_available_minor(self) -> int | None:
        accs = self.reserve_accounts
        return sum(self.available_kzt_minor(a) for a in accs) if accs else None

    @cached_property
    def savings_total_minor(self) -> int | None:
        accs = self.reserve_accounts
        return sum(to_minor(self.account_views[a.id].currentBalanceKzt) for a in accs) if accs else None

    @cached_property
    def savings_all_minor(self) -> int | None:
        """Every savings and deposit account, goal accounts included: what goals can be backed by (R018)."""
        accs = [a for a in self.usable_accounts if acc_svc.is_saving(a)]
        return sum(to_minor(self.account_views[a.id].currentBalanceKzt) for a in accs) if accs else None

    @cached_property
    def goals_available_minor(self) -> int:
        """Savings and deposits of goals that are not the reserve: shown apart, not counted in the calm reserve."""
        ids = {a.id for a in self.reserve_accounts}
        return sum(self.available_kzt_minor(a) for a in self.usable_accounts
                   if acc_svc.is_saving(a) and acc_svc.for_goal(a, self.goal_account_ids) and a.id not in ids)

    @cached_property
    def total_minor(self) -> int | None:
        """All money on usable accounts in tenge, frozen deposits included; None when there is no usable account."""
        accs = self.usable_accounts
        return sum(to_minor(self.account_views[a.id].currentBalanceKzt) - self.kzt_minor(a.credit_limit_minor or 0, a.currency)
                   for a in accs) if accs else None

    @cached_property
    def on_goal_accounts_minor(self) -> int:
        return sum(to_minor(self.account_views[a.id].currentBalanceKzt) for a in self.usable_accounts
                   if acc_svc.for_goal(a, self.goal_account_ids))

    def frozen_kzt_minor(self, a: Account) -> int:
        return to_minor(self.account_views[a.id].frozenKzt or 0)

    @cached_property
    def frozen_total_minor(self) -> int:
        return sum(self.frozen_kzt_minor(a) for a in self.usable_accounts)

    @cached_property
    def gap_pool_accounts(self) -> list[Account]:
        """The accounts of `gap_pool_minor`: usable ones, except savings and deposits linked to a goal (the forecast,
        the index and the stress module read the same money)."""
        return [a for a in self.usable_accounts if not acc_svc.for_goal(a, self.goal_account_ids)]

    @cached_property
    def gap_pool_minor(self) -> tuple[int, int]:
        """Money available in a cash gap (SoT-011): the available part of every usable account except savings and deposits
        linked to a goal (current, cash, savings, the open part of deposits; frozen money out), and the part of it on foreign-currency
        accounts. The forecast and the resilience index start from it; the daily limit uses `liquid_minor` only."""
        total = foreign = 0
        for a in self.gap_pool_accounts:  # money for goals is the user's, but not the pool a gap is paid from
            v = self.available_kzt_minor(a)
            total += v
            if a.currency != "KZT":
                foreign += v
        total = max(0, total - self.word_held_minor)  # set aside by word on those accounts: not the money of a gap
        foreign = min(foreign, total)
        return total, foreign

    @cached_property
    def word_held_by_goal(self) -> dict[int, int]:
        """Money put towards a goal by the person's word («Деньги уже отложены»): no operation is booked, so it still lies
        on a spendable account. It is the goal's, not free: the limit and the forecast leave it out (SoT-013). A goal
        linked to an account is read from that account instead; a withdrawal by word (a negative one) takes it back;
        the sum never exceeds what the goal holds nor the spendable money."""
        from app.models import GoalContribution

        by_goal: dict[int, int] = {}
        for g_id, v in self.db.execute(
                select(GoalContribution.goal_id, GoalContribution.applied_minor).where(
                    GoalContribution.user_id == self.user.id, GoalContribution.transaction_id.is_(None))):
            by_goal[g_id] = by_goal.get(g_id, 0) + v
        room = max(0, self.liquid_minor or 0)
        out: dict[int, int] = {}
        for g in self.db.scalars(select(Goal).where(Goal.user_id == self.user.id, Goal.account_id.is_(None),
                                                    Goal.id.in_(list(by_goal) or [0])).order_by(Goal.id)):
            take = min(max(0, by_goal[g.id]), max(0, g.saved_minor), room)
            if take > 0:
                out[g.id] = take
                room -= take
        return out

    @cached_property
    def word_held_minor(self) -> int:
        return sum(self.word_held_by_goal.values())

    @cached_property
    def earmarks(self) -> list:
        """Money lying on the user's accounts that is set aside for a named payment (services/earmark.py)."""
        from app.services import earmark

        return earmark.compute(self)

    def earmarked_on(self, accounts) -> int:
        ids = {a.id for a in accounts}
        return sum(e.amount_minor for e in self.earmarks if e.account_id in ids)

    @cached_property
    def earmarked_liquid_minor(self) -> int:
        """Set-aside money that lies on a spendable account: protected like a payout split, the payment it is for is
        taken off by `sts_one_off` (so the account's money is counted once)."""
        return self.earmarked_on(a for a in self.usable_accounts if acc_svc.is_liquid(a, self.goal_account_ids))

    @cached_property
    def earmarked_savings_minor(self) -> int:
        return self.earmarked_on(self.reserve_accounts)

    def reserve_days(self, early: bool = False) -> int | None:
        """How many days the available savings cover the essential expenses (BR-14): savings × 30 ÷ essential
        expenses of the month, rounded down; None when there are no savings accounts or the expenses are unknown.
        `early`: with the frozen deposits that allow an early withdrawal (reference only)."""
        sav, ess = self.savings_available_minor, self.essential_minor
        if sav is None or ess is None or ess <= 0:
            return None
        sav -= self.earmarked_savings_minor  # set aside for a named payment: not a reserve for living
        if early:
            sav += sum(self.frozen_kzt_minor(a) for a in self.usable_accounts
                       if a.early_withdrawal in ("yes", "lose_interest"))
        return max(0, sav) * 30 // ess

    # ---- derived, single source of truth with the overview
    @cached_property
    def liquid_minor(self) -> int | None:
        accs = [a for a in self.usable_accounts if acc_svc.is_liquid(a, self.goal_account_ids)]
        return sum(self.available_kzt_minor(a) for a in accs) if accs else None

    @cached_property
    def needs(self) -> list[DailyNeed]:
        return list(self.db.scalars(select(DailyNeed).where(DailyNeed.user_id == self.user.id).order_by(DailyNeed.id)))

    def _covered(self, n: DailyNeed) -> bool:
        """The need is already a confirmed payment or an active planned item."""
        active = {f"ob_{o.id}" for o in self.obligations if o.confirmed} | {f"pl_{p.id}" for p in self.planned}
        return n.covered_by in active

    def need_per_day(self, n: DailyNeed, day: date) -> Fraction:
        """Minor units of one need on a day; a monthly need is spread over the days of its month."""
        return Fraction(n.amount_minor, 1 if n.period == "day" else calendar.monthrange(day.year, day.month)[1])

    def need_on(self, day: date) -> Fraction:
        return sum((self.need_per_day(n, day)
                    for n in self.needs if not self._covered(n)), Fraction(0))

    @cached_property
    def split_held(self) -> list[tuple[str, int]]:
        """Items of a split salary (services/salary_split) that no goal or account holds: (name, amount) until they are
        marked done or the payout's period ends."""
        rows = self.db.scalars(select(SalarySplit).where(SalarySplit.user_id == self.user.id,
                                                         SalarySplit.until >= self.as_of))
        return [(x["name"], x["amountMinor"]) for r in rows for x in r.items if not x["word"] and not x["done"]]

    @cached_property
    def protected_minor(self) -> int:
        """Money the user set aside by confirming a payout split and has not marked as done, plus the own buffer."""
        rows = self.db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == self.user.id,
                                                              IncomeAllocation.status == "confirmed"))
        return (int(self.th.bufferMinor) + sum(x["amountMinor"] for r in rows for x in r.items)
                + self.sinking_reserve_minor + self.earmarked_liquid_minor + self.word_held_minor
                + sum(v for _, v in self.split_held))

    def protected_items(self) -> list[tuple[str, int]]:
        """What `protected_minor` is made of, by name, and the waiting part of a windfall: adds up to `limit_held_minor`."""
        out = [("Неприкосновенный остаток", int(self.th.bufferMinor))]
        rows = self.db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == self.user.id,
                                                              IncomeAllocation.status == "confirmed"))
        out += [(x["name"], x["amountMinor"]) for r in rows for x in r.items]
        out += self.split_held
        end = sinking.horizon_end(self.as_of, self.pay_days, self.settled_payouts, self.no_income_days, self.delayed_days)
        out += [(f"Копилка «{f.name}»: осталось отложить", f.still_this_month_minor)
                for f in self.sinking_funds if f.due > end]
        names = {p.id: p.name for p in self.planned}
        liquid = {a.id for a in self.usable_accounts if acc_svc.is_liquid(a, self.goal_account_ids)}
        out += [(f"Отложено под «{names.get(e.planned_id, e.name)}»", e.amount_minor)
                for e in self.earmarks if e.account_id in liquid]
        goal_names = {g.id: g.name for g in self.goals}
        out += [(f"Отложено в копилку «{goal_names.get(i, '')}»", v) for i, v in self.word_held_by_goal.items()]
        if self.windfall_held_minor:
            out.append(("Из разовой суммы, до вашего решения", self.windfall_held_minor))
        return [(name, amount) for name, amount in out if amount]

    @cached_property
    def windfall(self) -> tuple | None:
        """A big one-off income of the last month and the part of it the limit holds back (services/limit_inputs)."""
        from app.services import limit_inputs

        return limit_inputs.windfall(self)

    @property
    def windfall_held_minor(self) -> int:
        return self.windfall[1] if self.windfall else 0

    @property
    def limit_held_minor(self) -> int:
        """What the daily limit leaves out of the spendable money: the money set aside and the waiting part of a windfall.
        Only the limit: the radar and «Предлагаем отложить» see that part as free money."""
        return self.protected_minor + self.windfall_held_minor

    @property
    def limit_balance_minor(self) -> int:
        """The money the daily limit starts from: spendable accounts less `limit_held_minor`. Taken here and only here
        (also `SafeToSpend.balance_minor`), so no screen re-derives it."""
        return self.liquid_minor - self.limit_held_minor

    @cached_property
    def sinking_funds(self) -> list[sinking.Fund]:
        """Sinking funds of the yearly mandatory payments (services/sinking.py)."""
        return sinking.funds(self.db, self.user.id, self.planned, self.as_of,
                             {e.planned_id: e.amount_minor for e in self.earmarks})

    @cached_property
    def sinking_reserve_minor(self) -> int:
        """This month's contributions to the funds still to be put aside: protected like a confirmed split."""
        end = sinking.horizon_end(self.as_of, self.pay_days, self.settled_payouts, self.no_income_days, self.delayed_days)
        return sinking.reserve_minor(self.sinking_funds, end)

    def obligation_due_minor(self, o: Obligation, month: str) -> int:
        """What a payment still asks for in a month (SoT-011): 0 outside its active months; the month's amount (a rule
        or an override of the month, else the entered amount in tenge) less what linked operations paid; 0 when the
        user marked it paid. The daily limit and the forecast read it."""
        if not o.active_in(month):
            return 0
        if self.obligation_paid_minor(o, month) or self.obligation_marked(o, month):
            return self.obligation_left_minor(o, month)
        return self.obligation_month_minor(o, month)

    def sts_monthly(self) -> list[tuple]:
        from app.services import limit_inputs

        # the month before too: a payment of it may still be made until its last day (`Obligation.pay_until`)
        months = [month_key(add_months(self.as_of.replace(day=1), -1))] + rule_svc.months_ahead(self.as_of, 4)
        buf = limit_inputs.with_buffer
        return [(o.day_of_month, buf(self, pm.ob_minor(self.db, o, self.month), o.currency), o.name, f"ob_{o.id}", o.ends_at,
                 {m: buf(self, self.obligation_due_minor(o, m), o.currency) for m in months}, o.pay_until) for o in self.obligations if o.confirmed]

    def sts_one_off(self) -> list[sts_svc.Payment]:
        """Planned expenses on their dates; a yearly payment with a sinking fund takes from the current accounts only
        what the fund does not cover. Overdue loan debt is due today; foreign money has a reserve for the rate."""
        from app.services import limit_inputs

        saved = {f.planned_id: f.saved_minor for f in self.sinking_funds}
        for e in self.earmarks:  # money put aside for the payment on the user's own account covers it as a fund does
            saved[e.planned_id] = saved.get(e.planned_id, 0) + e.amount_minor
        return limit_inputs.overdue(self) + [
            sts_svc.Payment(p.due_on, max(0, limit_inputs.with_buffer(self, self.planned_left_minor(p), p.currency)
                                          - saved.get(p.id, 0)), p.name, f"pl_{p.id}")
            for p in self.planned if p.direction == "expense"]

    @cached_property
    def sts(self) -> sts_svc.SafeToSpend | None:
        if self.liquid_minor is None:
            calclog.step("safe_daily", None, note="нет текущих счетов с известным остатком: лимит не считается")
            return None
        with calclog.group("safe_to_spend", note="domain/safe_to_spend.compute") as g:
            if calclog.on():
                self._log_sts_inputs()
            st = self._sts()
            if calclog.on():
                self._log_sts_result(st)
            g["output"] = to_major(st.safe_daily_minor)
        return st

    def _sts(self, without_minor: int | None = None, extra: list[sts_svc.Payment] = ()) -> sts_svc.SafeToSpend:
        """without_minor: the limit as if this money had not come (limit_inputs.windfall asks it); None = the real one.
        extra: payments that are not in the plan (services/spend_check asks «what if I spend this today»)."""
        from app.services import limit_inputs

        held = self.limit_held_minor if without_minor is None else self.protected_minor + without_minor
        return sts_svc.compute(self.as_of, self.liquid_minor - held,
                               self.pay_days, self.sts_monthly(), self.sts_one_off() + list(extra), self.limit_need_on,
                               self.settled_payouts, no_income_days=self.no_income_days, delayed=self.delayed_days, levels=limit_inputs.levels(self),
                               flexible=limit_inputs.flexible(self), incoming=list(self.planned_income.items()))

    @property
    def limit_daily_minor(self) -> int | None:
        """The whole daily budget of the limit's mode, everyday needs included; `sts.safe_daily_minor` is what is left
        over the needs."""
        return None if self.sts is None else self.sts.limit_daily_minor

    # ---- calculation log of the limit (core/calclog.py): only when a log is collected, never otherwise
    def checkpoint_source(self, a: Account) -> str:
        cp = self.checkpoints.get(a.id)
        return "statement" if cp is not None and cp.source == "statement" else "manual"

    def _log_sts_inputs(self) -> None:
        accs = [a for a in self.usable_accounts if acc_svc.is_liquid(a, self.goal_account_ids)]
        rates = {a.currency: fx.factor(self.db, a.currency) for a in accs if a.currency != "KZT"}
        calclog.step("liquid", to_major(self.liquid_minor), inputs={
            f"{a.bank} · {a.name} (#{a.id})": calclog.inp(
                {"kzt": to_major(self.available_kzt_minor(a)), "currency": a.currency, "kind": a.kind,
                 "asOf": cp.as_of if (cp := self.checkpoints.get(a.id)) else None},
                self.checkpoint_source(a)) for a in accs},
            fx=rates or None, note="доступные деньги текущих счетов, наличных и свободных депозитов")
        calclog.step("protected", to_major(self.protected_minor), inputs={
            "buffer": calclog.inp(to_major(int(self.th.bufferMinor)), "manual"),
            "allocations": calclog.inp(to_major(self.protected_minor - int(self.th.bufferMinor)
                                                - self.sinking_reserve_minor), "confirmed"),
            "sinkingFunds": calclog.inp(to_major(self.sinking_reserve_minor), "computed")},
            rules=["подтверждённые распределения выплат (AllocationRule → IncomeAllocation) до отметки «сделано»",
                   "взносы копилок годовых обязательных платежей, ещё не отложенные в этом месяце (services/sinking.py)"])
        calclog.step("free", to_major(self.liquid_minor - self.protected_minor), note="liquid − protected")
        calclog.step("incomes", self.pay_days, inputs={"delayed": calclog.inp(sorted(self.delayed_days), "manual"),
                                                  "plannedIncome": calclog.inp({d.isoformat(): to_major(v) for d, v in sorted(self.planned_income.items())},
                                                                               "manual")} | {
            f"{i.name} (#{i.id})": calclog.inp({"day": i.day_of_month}, "confirmed") for i in self.confirmed_incomes},
            note="граница горизонта — день перед ближайшей подтверждённой выплатой после сегодня")
        calclog.step("needs", None, inputs={
            f"{n.name} (#{n.id})": calclog.inp({"amount": to_major(n.amount_minor), "period": n.period,
                                                "covered": self._covered(n)}, "manual") for n in self.needs}
            or {"perDay": calclog.inp(to_major(round(self.limit_needs.per_day)), self.limit_needs.source)},
            rules=["нужда, уже входящая в платёж или плановую статью (covered_by), не вычитается второй раз"])
        calclog.step("planned", None, inputs={
            f"{p.name} (#{p.id})": calclog.inp({"left": to_major(self.planned_left_minor(p)), "due": p.due_on,
                                                "repeat": p.repeat, "mandatory": p.mandatory, "movable": p.movable,
                                                "currency": p.currency}, "manual")
            for p in self.planned if p.direction == "expense"},
            fx={p.currency: fx.factor(self.db, p.currency) for p in self.planned if p.currency != "KZT"} or None)
        strategy = getattr(self.user, "spend_strategy", None)
        if strategy:
            calclog.step("strategy", strategy, source="manual", note="стратегия трат считается поверх лимита и его не меняет")

    def _log_sts_result(self, st: sts_svc.SafeToSpend) -> None:
        calclog.step("horizon", {"days": st.days, "until": st.until, "kind": st.horizon, "nextIncome": st.next_income})
        calclog.step("payments", to_major(st.committed_minor), inputs={
            f"{p.name} [{p.ref}]": calclog.inp({"due": p.due, "amount": to_major(p.amount_minor)},
                                               "confirmed" if p.ref.startswith("ob_") else "manual") for p in st.payments})
        calclog.step("needs_total", to_major(st.needs_minor))
        calclog.step("due_by_day", [to_major(x) for x in st.due], note="всё, что наступает в каждый день горизонта")
        if any(st.incoming):
            calclog.step("incoming_by_day", [to_major(x) for x in st.incoming],
                         note="плановый доход; считается со следующего дня: расход дня раньше дохода")
        tight = sts_svc.tightest_day(st.balance_minor, st.net)
        if tight is not None:
            i, left = tight
            calclog.step("tightest_day", {"date": self.as_of + timedelta(days=i), "day": i + 1, "left": to_major(left),
                                          "perDay": to_major(max(0, left) // (i + 1))},
                         note="min F(d)/d; округление вниз до целого тенге")
        calclog.step("deficit", to_major(st.deficit_minor), inputs={"firstDeficitDay": calclog.inp(st.first_deficit_day)})
        calclog.step("mode", st.mode, inputs={"limitDaily": calclog.inp(to_major(st.limit_daily_minor)),
                                              "needsDaily": calclog.inp(to_major(st.needs_daily_minor)),
                                              "runwayDays": calclog.inp(st.runway_days)})
        calclog.step("safe_daily", to_major(st.safe_daily_minor), note="floor(max(0, min F(d)/d)) до целого тенге")
