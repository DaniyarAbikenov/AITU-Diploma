"""Synthetic money lives for the backtest: years of daily operations of invented people with a known truth.

Unlike `synthetic.py` (a demo statement of one bank), this generator writes the operations the forecast reads
(after import: categorized, own transfers removed) and keeps what it put in: the expected everyday spending of every
day, the dates of one-off purchases, the schedules of loans, instalments, rent, utilities and subscriptions. So the
backtest can check that a method finds an effect that is known to be there, not only measure its error.

Deterministic: the same profile, seed and dates give the same operations on any computer (numpy PCG64).
Nothing here comes from a real person; prices follow the official yearly inflation of Kazakhstan (see CPI)."""
from __future__ import annotations

import calendar
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

import numpy as np

from app.domain import calendar_features as cal
from app.domain.context import Ob, Tx

# Consumer prices, Kazakhstan, December to December, %. 2022-2025: Bureau of National Statistics (stat.gov.kz);
# 2014-2021: the same series as remembered, rounded; 2026: assumed. Synthetic data only needs a realistic path.
CPI = {2014: 7.4, 2015: 13.6, 2016: 8.5, 2017: 7.1, 2018: 5.3, 2019: 5.4, 2020: 7.5, 2021: 8.4, 2022: 20.3,
       2023: 9.8, 2024: 8.6, 2025: 12.3, 2026: 12.0, 2027: 10.0}
# Tenge per dollar, rough yearly levels with the 2022 spring jump; drives the prices of imported goods.
USD = {2014: 180, 2015: 220, 2016: 342, 2017: 326, 2018: 344, 2019: 383, 2020: 413, 2021: 426, 2022: 460,
       2023: 456, 2024: 470, 2025: 510, 2026: 500, 2027: 500}

MERCHANTS = {
    "food": ["Magnum", "Small", "Galmart", "Anvar", "Toimart", "Arzan"],
    "cafe": ["Glovo", "Wolt", "Coffee Boom", "Dodo Pizza", "Bahandi", "Salam Bro"],
    "transport": ["Yandex Go", "Onay", "Helios АЗС", "inDriver"],
    "health": ["Europharma", "Аптека Биосфера", "Invitro"],
    "shopping": ["Wildberries", "Kaspi Магазин", "Ozon", "Sulpak"],
    "leisure": ["Kinopark", "Chaplin", "Фитнес Invictus", "Ticketon"],
    "transfers": ["Перевод другу", "Перевод родственнику"],
    "other": ["Прочие покупки", "Почта"],
    "education": ["Книжный Меломан", "Курсы онлайн"],
}
ONE_OFF_KINDS = [("shopping", "техника"), ("leisure", "путёвка"), ("other", "ремонт"), ("education", "экзамен"),
                 ("health", "лечение")]
FX_JUMP = 1.12  # spring 2022: the tenge fell for two months, imported goods followed
FX_FOLLOW = {"shopping": 0.6, "health": 0.45, "transport": 0.3, "food": 0.25, "cafe": 0.1, "leisure": 0.3}


@dataclass
class Profile:
    name: str
    level: float  # everyday spending per day at the start, tenge of that time
    shares: dict[str, tuple[float, float, float]]  # category -> (share of level, purchases per day, sigma of size)
    weekday: tuple[float, ...] = (0.9, 0.9, 0.95, 1.0, 1.15, 1.25, 0.85)
    payday_boost: float = 1.3  # spending on the three days from an income
    season: dict[int, float] = field(default_factory=lambda: {12: 1.3, 1: 0.85, 3: 1.05, 8: 1.05, 9: 1.1})
    holiday: float = 1.5
    eve: float = 1.6
    drift_sd: float = 0.07  # monthly shock of the log level
    drift_rho: float = 0.85
    oneoff_rate: float = 3.0  # one-off large purchases a year
    oneoff_size: tuple[float, float] = (12, 45)  # in days of the level
    oneoff_common: float = 0.0  # share of one-offs bought at an everyday merchant of their category (harder to tell)
    income: str = "salary"  # salary | stipend | irregular
    income_amount: float = 600_000
    rent: float = 0.0
    utilities: float = 25_000
    loan: float = 0.0
    mortgage: float = 0.0
    installments: float = 0.8  # new instalment plans a year
    subscriptions: tuple[tuple[str, float, int], ...] = (("Yandex Plus", 2_490, 3), ("Spotify", 1_990, 17))
    yearly: tuple[tuple[str, float, int, int], ...] = (("Apple iCloud год", 14_900, 4, 11),)  # name, amount, month, day
    kindergarten: float = 0.0
    quarter: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)  # spending by quarter of the year (synthetic_kz.json)
    shock: tuple[date, float] | None = None  # (day, share): from that day the level of spending is higher by the share
    ratio: float = 0.0  # share of the income spent over the life (synthetic_kz fits the level to it; 0 = not used)
    pension_day: int = 10  # income = "pension": the day of the month


def _shares(**kw) -> dict[str, tuple[float, float, float]]:
    total = sum(v[0] for v in kw.values())
    return {k: (v[0] / total, v[1], v[2]) for k, v in kw.items()}


PROFILES = {
    "student": Profile(
        "student", 3_800, _shares(food=(0.30, 0.8, 0.6), cafe=(0.30, 1.0, 0.5), transport=(0.15, 0.9, 0.5),
                                  shopping=(0.10, 0.08, 0.8), leisure=(0.08, 0.1, 0.6), health=(0.03, 0.05, 0.7),
                                  transfers=(0.04, 0.05, 0.9)),
        weekday=(0.85, 0.9, 0.9, 1.0, 1.3, 1.35, 0.7), payday_boost=1.4,
        season={6: 0.8, 7: 0.75, 8: 0.85, 9: 1.25, 12: 1.25}, drift_sd=0.09, oneoff_rate=1.5, income="stipend",
        income_amount=160_000, rent=0, utilities=0, installments=0.5, subscriptions=(("Spotify", 1_990, 17),), yearly=()),
    "salary": Profile(
        "salary", 9_500, _shares(food=(0.35, 0.9, 0.7), cafe=(0.15, 0.6, 0.5), transport=(0.15, 0.7, 0.6),
                                 shopping=(0.15, 0.15, 0.9), leisure=(0.06, 0.08, 0.7), health=(0.05, 0.08, 0.8),
                                 transfers=(0.06, 0.1, 1.0), other=(0.03, 0.1, 0.8)),
        rent=220_000, utilities=28_000, loan=87_500, income_amount=620_000),
    "irregular": Profile(
        "irregular", 7_000, _shares(food=(0.35, 0.8, 0.7), cafe=(0.18, 0.6, 0.6), transport=(0.17, 0.6, 0.6),
                                    shopping=(0.14, 0.12, 0.9), leisure=(0.06, 0.06, 0.7), health=(0.05, 0.06, 0.8),
                                    transfers=(0.05, 0.08, 1.0)),
        payday_boost=1.5, drift_sd=0.1, income="irregular", income_amount=450_000, rent=160_000, utilities=22_000,
        installments=1.2),
    "family": Profile(
        "family", 16_000, _shares(food=(0.45, 1.2, 0.7), cafe=(0.08, 0.4, 0.5), transport=(0.14, 0.7, 0.6),
                                  shopping=(0.14, 0.2, 0.9), leisure=(0.05, 0.06, 0.7), health=(0.07, 0.12, 0.8),
                                  education=(0.03, 0.05, 0.6), transfers=(0.04, 0.08, 1.0)),
        weekday=(0.9, 0.9, 0.9, 0.95, 1.05, 1.5, 0.8), season={12: 1.35, 1: 0.85, 8: 1.3, 9: 1.15, 3: 1.05},
        oneoff_rate=3.5, income_amount=900_000, mortgage=210_000, utilities=38_000, kindergarten=55_000),
}


@dataclass
class Schedule:
    """A regular payment the generator put in: known dates and amounts."""
    merchant: str
    category: str
    kind: str  # rent | utility | credit | installment | subscription
    day: int
    amount: float
    start: date
    end: date
    yearly: bool = False
    dates: list[date] = field(default_factory=list)


@dataclass
class Truth:
    profile: str
    start: date
    end: date
    expected: np.ndarray  # expected everyday spending of each day without one-offs (start..end)
    level: np.ndarray  # the slow part of it: level x prices x drift, no calendar
    oneoffs: list[Tx]
    schedules: list[Schedule]
    paydays: list[date]

    def on(self, d: date) -> float:
        return float(self.expected[(d - self.start).days])


@dataclass
class Life:
    txs: list[Tx]
    truth: Truth

    def obligations_today(self, today: date) -> list[Ob]:
        """The plan as a user would have it entered at the end: rent, utilities and the instalments that run now."""
        out = []
        for s in self.truth.schedules:
            if s.kind in ("rent", "utility", "installment") and not s.yearly and s.start <= today <= s.end + timedelta(days=31):
                out.append(Ob(s.merchant, s.kind, s.amount, s.day, f"{s.end.year}-{s.end.month:02d}"))
        return out


def price_index(d: date, start: date) -> float:
    """Price level on day d relative to the start: monthly compounding of the yearly inflation."""
    return _pidx(d.year, d.month, start.year, start.month)


@lru_cache(maxsize=None)
def _pidx(y: int, m: int, sy: int, sm: int) -> float:
    if (y, m) <= (sy, sm):
        return 1.0
    py, pm = (y - 1, 12) if m == 1 else (y, m - 1)
    return _pidx(py, pm, sy, sm) * (1 + CPI.get(py, 8.0) / 100) ** (1 / 12)


def usd_rate(d: date) -> float:
    return USD.get(d.year, 500) * (FX_JUMP if (d.year, d.month) in ((2022, 3), (2022, 4)) else 1.0)


def _shift_weekday(d: date) -> date:
    """Salary falls on the Friday before a weekend."""
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def generate(profile: str | Profile, start: date, end: date, seed: int) -> Life:
    p = PROFILES[profile] if isinstance(profile, str) else profile
    rng = np.random.default_rng(seed)
    n = (end - start).days + 1
    days = [start + timedelta(days=i) for i in range(n)]
    txs: list[Tx] = []

    # income first: the payday effect follows it
    pay: list[date] = []
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        last = calendar.monthrange(y, m)[1]
        infl = price_index(date(y, m, 1), start)
        if p.income == "salary":
            for day, part, name in ((5, 0.6, "ТОО «Альфа» — зарплата"), (20, 0.4, "ТОО «Альфа» — аванс")):
                d = _shift_weekday(date(y, m, min(day, last)))
                pay.append(d)
                txs.append(Tx(d, round(p.income_amount * infl * part, -2), "income", merchant=name))
        elif p.income == "pension":
            d = date(y, m, min(p.pension_day, last))
            pay.append(d)
            txs.append(Tx(d, round(p.income_amount * infl, -2), "income", merchant="Пенсионные выплаты"))
        elif p.income == "stipend":
            d = date(y, m, min(25, last))
            pay.append(d)
            txs.append(Tx(d, round(p.income_amount * infl, -2), "income", merchant="Стипендия и подработка"))
        else:
            for _ in range(rng.poisson(2.2)):
                d = date(y, m, int(rng.integers(1, last + 1)))
                pay.append(d)
                txs.append(Tx(d, round(p.income_amount / 2.2 * infl * rng.lognormal(0, 0.5), -2), "income",
                              merchant="Оплата по договору"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    pay.sort()

    # the slow level: prices x a monthly AR(1) drift of habits
    months = sorted({(d.year, d.month) for d in days})
    drift, x = {}, 0.0
    for ym in months:
        x = p.drift_rho * x + rng.normal(0, p.drift_sd)
        drift[ym] = math.exp(x)
    level = np.array([p.level * price_index(d, start) * drift[(d.year, d.month)]
                      * (1 + p.shock[1] if p.shock and d >= p.shock[0] else 1.0) for d in days])

    expected = np.zeros(n)
    k_pay = 0
    for i, d in enumerate(days):
        while k_pay + 1 < len(pay) and pay[k_pay + 1] <= d:
            k_pay += 1
        mult = p.weekday[d.weekday()] * p.season.get(d.month, 1.0) * p.quarter[(d.month - 1) // 3]
        if pay and pay[k_pay] <= d and (d - pay[k_pay]).days < 3:
            mult *= p.payday_boost
        hk = cal.holiday_kind(d)
        mult *= p.holiday if hk == "holiday" else p.eve if hk == "eve" else 1.0
        jump = FX_JUMP if (d.year, d.month) in ((2022, 3), (2022, 4)) else 1.0
        for cat, (share, rate, sigma) in p.shares.items():
            follow = FX_FOLLOW.get(cat, 0.0)
            mean_day = level[i] * share * mult * (1 + follow * (jump - 1))
            expected[i] += mean_day
            count = rng.poisson(rate * mult)
            if count == 0:
                continue
            size_mean = mean_day / (rate * mult)  # so that the expected amount of the day is mean_day
            mu = math.log(size_mean) - sigma ** 2 / 2
            for amount in rng.lognormal(mu, sigma, count):
                names = MERCHANTS[cat]
                txs.append(Tx(d, -round(float(amount), -1), cat, merchant=names[int(rng.integers(len(names)))]))

    # one-off large purchases: rare merchants, known dates
    oneoffs = []
    for i, d in enumerate(days):
        if rng.random() < p.oneoff_rate / 365:
            cat, what = ONE_OFF_KINDS[int(rng.integers(len(ONE_OFF_KINDS)))]
            amount = -round(float(level[i] * rng.uniform(*p.oneoff_size)), -2)
            name = f"Разовая покупка: {what} №{len(oneoffs) + 1}"
            if p.oneoff_common and rng.random() < p.oneoff_common and cat in MERCHANTS:
                name = MERCHANTS[cat][0]
            t = Tx(d, amount, cat, merchant=name)
            oneoffs.append(t)
            txs.append(t)

    schedules = _schedules(p, start, end, rng)
    for s in schedules:
        for d in s.dates:
            amount = s.amount
            if s.kind == "utility":
                amount *= (1.7 if d.month in (11, 12, 1, 2, 3) else 1.0) * price_index(d, start) * rng.uniform(0.92, 1.08)
            elif s.kind in ("rent", "subscription", "education"):
                amount *= price_index(date(d.year, 1, 1), start) if s.kind == "rent" else 1.0
            txs.append(Tx(d, -round(amount, -1), s.category, merchant=s.merchant))
    txs.sort(key=lambda t: t.on)
    return Life(txs, Truth(p.name, start, end, expected, level, oneoffs, schedules, pay))


def _monthly_dates(day: int, start: date, end: date, rng, jitter: int = 1) -> list[date]:
    out = []
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        last = calendar.monthrange(y, m)[1]
        d = date(y, m, min(day, last)) + timedelta(days=int(rng.integers(0, jitter + 1)))
        if start <= d <= end:
            out.append(d)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _schedules(p: Profile, start: date, end: date, rng) -> list[Schedule]:
    out = []

    def add(merchant, category, kind, day, amount, s=start, e=end, yearly=False, month=1):
        if yearly:
            dates = [date(y, month, day) for y in range(s.year, e.year + 1) if s <= date(y, month, day) <= e]
        else:
            dates = _monthly_dates(day, s, e, rng)
        out.append(Schedule(merchant, category, kind, day, amount, s, e, yearly, dates))

    if p.rent:
        add("Аренда квартиры", "housing", "rent", 1, p.rent)
    if p.utilities:
        add("Алсеко ЖКУ", "housing", "utility", 12, p.utilities)
    if p.mortgage:
        add("Отбасы банк ипотека", "credit", "credit", 25, p.mortgage)
    if p.kindergarten:
        add("Детский сад «Балапан»", "education", "education", 5, p.kindergarten)
    if p.loan:  # a cash loan over three years in the middle of the history
        s = start + timedelta(days=(end - start).days // 3)
        add("Halyk Кредит наличными", "credit", "credit", 15, p.loan, s, min(end, s + timedelta(days=3 * 365)))
    for name, amount, day in p.subscriptions:
        add(name, "subscriptions", "subscription", day, amount)
    for name, amount, month, day in p.yearly:
        add(name, "subscriptions", "subscription", day, amount, yearly=True, month=month)
    d, k = start, 0
    while True:
        d += timedelta(days=int(rng.exponential(365 / max(p.installments, 0.01))))
        if d > end:
            break
        k += 1
        term = int(rng.choice([3, 6, 12, 24]))
        amount = round(float(rng.uniform(12_000, 60_000)), -2)
        s = d.replace(day=1)
        e = min(end, s + timedelta(days=31 * term - 1))
        add(f"Kaspi Рассрочка — покупка {k}", "credit", "installment", 10, amount, s, e)
    return out
