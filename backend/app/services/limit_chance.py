"""The daily limit with a probability (experiment of research/safe-limit/spec-v2.md), next to the simple one.

The simple limit trusts the calendar: the next payout comes on its day, money that is not confirmed does not come. Here
the same question is asked of many futures, one run of the forecast engine without everyday spending:

  x_i = min over the days t before the payout of future i of B_i(t) / t      (what can be spent a day, needs included)
  the limit = the alpha quantile of x_i                (`limit.alpha`, 0.1: in 9 futures of 10 the money lasts)
  chance    = the share of futures where x_i is at least the simple limit

What differs between futures: how many days late (or early) a payout comes, by the user's own history; income that is not
confirmed, with its probability (engine/income_model); the rate for payments in a foreign currency. With none of these
every x_i is the simple limit. The money, the payments and their order are those of the simple limit (`Snapshot.sts`).

It changes nothing on the screen by itself. It is not stored: one run takes about two milliseconds, less than reading the
inputs, which the simple limit needs anyway."""
import logging
from dataclasses import dataclass, replace
from datetime import timedelta

import numpy as np

from app.domain import montecarlo as mc
from app.domain import safe_to_spend as sts_svc
from app.domain.context import Context, Due
from app.domain.income_model import CONFIRMED, Payout
from app.domain.months import add_months, month_key
from app.services import expected_income, fx_vol, income_links

log = logging.getLogger(__name__)
PATHS = 2000
HISTORY_MONTHS, ENOUGH_PAYOUTS = 12, 3  # payouts behind the delays; fewer seen: the calendar is trusted


@dataclass(frozen=True)
class Chance:
    limit_daily_minor: int  # the whole daily budget, needs included, as `SafeToSpend.limit_daily_minor`
    chance: float  # of the simple limit lasting to the next payout (the end of the horizon without one)
    alpha: float
    delays_known: bool  # every awaited payout has enough history
    delays_vary: bool  # some awaited payout came on different days in the past: the date is a real risk


def payout_delays(s) -> dict[int, tuple[int, ...]]:
    """Source id -> days between the calendar date and the arrival of its past payouts (negative: early). A linked
    operation first, else one that looks like the payout and is not closer to another one; either only inside the days of
    the payout (sts.payout_window). A payout that is not seen says
    nothing (it may have come to a bank that is not loaded)."""
    from app.services import money_plan

    first = s.as_of.replace(day=1)
    months = [add_months(first, -k) for k in range(HISTORY_MONTHS + 1)]
    dates = [(i, d) for i in s.incomes for m in months
             if i.pays_in(month_key(m)) and (d := sts_svc.monthly_date(m.year, m.month, i.day_of_month)) < s.as_of]
    picked = income_links.by_payout(s.db, s.user)
    used = {t.id for ts in picked.values() for t in ts}
    windows = {(i.id, d): sts_svc.payout_window(d, i.day_from) for i, d in dates}
    inside = lambda on, key: windows[key][0] <= on <= windows[key][1]  # noqa: E731
    since = min((w[0] for w in windows.values()), default=s.as_of)
    ops = [t for t in s.cashflow_any(since, s.as_of)
           if t.id not in used and not t.voided and s.amount(t) > 0]
    near = {}  # (source, date) -> its operations, each given to the closest payout it looks like
    for t in ops:
        on = s.day(t)
        fits = [(t.merchant.strip().lower() != i.name.strip().lower(), abs((on - d).days), d, i.id) for i, d in dates
                if inside(on, (i.id, d)) and money_plan._is_payout(s, t, i, d)]
        if fits:
            _, _, d, source = min(fits)
            near.setdefault((source, d), []).append(on)
    out: dict[int, list[int]] = {}
    for i, d in dates:
        linked = [on for t in picked.get((i.id, d), []) if inside(on := s.day(t), (i.id, d))]
        if seen := linked or near.get((i.id, d)):
            out.setdefault(i.id, []).append((min(seen, key=lambda on: abs((on - d).days)) - d).days)
    return {k: tuple(v) for k, v in out.items() if len(v) >= ENOUGH_PAYOUTS}


def _arrivals(s, delays, n: int, seed: int) -> np.ndarray | None:
    """(n,) days from today to the first confirmed payout of each future; None when no payout is ahead. The dates are
    those of the simple limit, each moved by a delay of its own source."""
    start, out = s.as_of + timedelta(days=1), None
    for i in s.counted_incomes:
        if not i.pays_in(month_key(sts_svc.next_monthly(start, i.day_of_month))):
            continue  # as Snapshot.pay_days
        day = (sts_svc.next_payout(start, i.day_of_month, s.settled_payouts) - s.as_of).days
        a = np.maximum(1, day + mc.draw_delays(delays.get(i.id, ()), n, seed, i.id))
        out = a if out is None else np.minimum(out, a)
    for _, d in s.delayed_payouts:  # the date the user gave is taken as it is
        a = np.full(n, (d - s.as_of).days)
        out = a if out is None else np.minimum(out, a)
    return out


def compute(s, n: int = PATHS) -> Chance | None:
    """None without the simple limit."""
    st = s.sts
    if st is None:
        return None
    cfg, seed = s.limit_settings, s.user.id * 100003  # not of the day: the figure moves with the data only
    delays = payout_delays(s)
    ends = _arrivals(s, delays, n, seed)
    if ends is None:
        ends = np.full(n, st.days)
    days = int(ends.max())

    skipped = {p.ref for p in st.skipped}
    payments = [p for p in sts_svc._payments(s.as_of, days, s.sts_monthly(), s.sts_one_off()) if p.ref not in skipped]
    today = sum(p.amount_minor for p in payments if p.due == s.as_of)
    payouts = [_next_day(p, delays.get(p.source, ())) for p in expected_income.load(s.db, s.user, s.as_of, days)
               if p.status != CONFIRMED]
    ctx = Context(as_of=s.as_of, balance=(s.liquid_minor - s.limit_held_minor - today) / 100, obligations=[], incomes=[],
                  txs=[], cat_names={}, cat_fx={}, payouts=payouts,
                  planned=[Due(p.name, p.due, p.amount_minor / 100) for p in payments if p.due > s.as_of])
    money = mc.simulate(ctx, days - 1, n, seed, variable_spend=False)  # column k: the money left on day k + 1
    money += _rate_gain(s, payments, days, n, seed)
    a_day = money / np.arange(1, days + 1)
    a_day[np.arange(days) >= ends[:, None]] = np.inf  # the payout has come: its future is over
    x = a_day.min(axis=1) + 1e-6
    alpha = float(cfg["limit.alpha"])
    return Chance(limit_daily_minor=max(0, int(np.quantile(x, alpha, method="lower"))) * 100,
                  chance=float((x >= st.limit_daily_minor / 100).mean()), alpha=alpha,
                  delays_known=all(i.id in delays for i in s.counted_incomes),
                  delays_vary=any(len(set(v)) > 1 for v in delays.values()))


def _next_day(p: Payout, delays: tuple[int, ...]) -> Payout:
    """Money counts from the day after it comes: a day's payments and spending are before its income, as in the simple
    limit (money_plan.deficit_with_expected)."""
    if p.monthly:
        return replace(p, delays=tuple(d + 1 for d in delays or (0,)))
    return replace(p, on=p.on + timedelta(days=1), on_to=p.on_to and p.on_to + timedelta(days=1))


def _rate_gain(s, payments, days: int, n: int, seed: int) -> np.ndarray | float:
    """What the reserve on foreign payments leaves (or lacks) at the rate of each future: a random walk of the rate with
    `limit.fx_daily_sd` a day, instead of the fixed reserve `fx.buffer` the payments carry."""
    foreign = {f"ob_{o.id}" for o in s.obligations if (o.currency or "KZT") != "KZT"}
    foreign |= {f"pl_{p.id}" for p in s.planned if (p.currency or "KZT") != "KZT"}
    items = [p for p in payments if p.ref in foreign]
    if not items:
        return 0.0
    cfg = s.limit_settings
    sd = cfg["limit.fx_daily_sd"]
    if cfg.get("limit.fx_vol_auto"):  # the estimate from published rates, when there are enough of them (services/fx_vol.py)
        sd = fx_vol.daily_sd(s.db, s.as_of) or sd
    steps = np.random.default_rng(seed + 104729).normal(0.0, sd, (n, days))
    steps[:, 0] = 0.0  # today's rate is known
    rate = np.exp(np.cumsum(steps, axis=1))
    out = np.zeros((n, days))
    for p in items:
        k, held = (p.due - s.as_of).days, p.amount_minor / 100
        out[:, k:] += (held - held / (1 + cfg["fx.buffer"]) * rate[:, k])[:, None]
    return out


def safe(s) -> Chance | None:
    """For the screens: the experiment never takes the simple limit down with it."""
    try:
        return compute(s)
    except Exception:
        log.exception("limit_chance failed; the simple limit is shown alone")
        return None
