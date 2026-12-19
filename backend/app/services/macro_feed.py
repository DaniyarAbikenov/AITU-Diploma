"""Official macro facts for the live forecast: inflation (stat.gov.kz) and the dollar rate (National Bank).

Only published facts are read; nothing is forecast here. A series older than its limit is not used and the reason is
kept (`Used.reasons`), so the screen and "Откуда это число" can say that the factor was left out. The factors move the
level of everyday spending the way the backtest's methods `ext_cpi` / `ext_fx` / `ext_both` do (engine/external.py);
they are off by default (`macro.forecast` = 0) until the measured gain justifies switching them on
(evaluation/macro_gain.py, docs/backlog/ideas.md, task 5.1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.engine.external import Macro, published
from app.models import FxRateHistory, MacroSeries, SystemVariable
from app.services import sysvars
from app.services.ledger import add_months

CPI_CODES = ("cpi", "cpi_food", "cpi_nonfood", "cpi_services", "cpi_transport", "cpi_housing", "cpi_health")

# key -> (default, title, unit, lowest, highest)
VARIABLES: dict[str, tuple[float, str, str | None, float, float]] = {
    "macro.forecast": (0, "Макро в прогнозе: учитывать инфляцию и курс доллара в расходах (0 — нет, 1 — да)", None, 0, 1),
    "macro.cpi_max_age_days": (75, "Макро: инфляция старше этого срока с даты публикации не используется", "дн.", 30, 400),
    "macro.fx_max_age_days": (7, "Макро: курс старше этого срока не используется", "дн.", 1, 60),
}


@dataclass
class Used:
    """What the forecast took from the macro series, for the screen and the explanation."""
    enabled: bool = False
    cpi_month: date | None = None
    cpi_published: date | None = None
    cpi: float | None = None  # headline, % y/y
    cpi_used: bool = False
    fx_date: date | None = None
    fx: float | None = None  # tenge per dollar
    fx_used: bool = False
    index_rate: float | None = None  # annual % the plan's payments and incomes were indexed by (the user's switch)
    reasons: list[str] = field(default_factory=list)

    def api(self) -> dict:
        return {"enabled": self.enabled, "cpiUsed": self.cpi_used, "fxUsed": self.fx_used,
                "cpiMonth": self.cpi_month.isoformat() if self.cpi_month else None,
                "cpiPublished": self.cpi_published.isoformat() if self.cpi_published else None, "cpi": self.cpi,
                "indexRate": self.index_rate, "fxDate": self.fx_date.isoformat() if self.fx_date else None, "fx": self.fx, "reasons": self.reasons}


def settings(db: Session) -> dict[str, float]:
    out = {k: d for k, (d, *_r) in VARIABLES.items()}
    for k, v in sysvars.get_many(db, "macro.").items():
        if k in VARIABLES and isinstance(v, (int, float)) and not isinstance(v, bool) and VARIABLES[k][3] <= v <= VARIABLES[k][4]:
            out[k] = v
    return out


def check_variable(db: Session, key: str, value) -> None:
    if key in VARIABLES:
        _d, title, _u, lo, hi = VARIABLES[key]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not lo <= value <= hi:
            raise ApiError(422, f"{title}: число от {lo} до {hi}")


def ensure_variables(db: Session) -> None:
    have = set(db.scalars(select(SystemVariable.key).where(SystemVariable.key.in_(VARIABLES))))
    for key, (value, title, unit, _lo, _hi) in VARIABLES.items():
        if key not in have:
            sysvars.put(db, key, value, None, category="other", title_ru=title, unit=unit, note="значение по умолчанию")
    db.commit()


def load(db: Session, as_of: date) -> Macro:
    """Everything published by `as_of`. Monthly dollar points of nbk are dated at the month's last day: the value
    stored for a month is its closing rate, never earlier."""
    cpi: dict[date, dict[str, float]] = {}
    for r in db.scalars(select(MacroSeries).where(MacroSeries.code.in_(CPI_CODES), MacroSeries.source != "demo-seed")):
        if published(r.as_of) <= as_of:
            cpi.setdefault(r.as_of, {})[r.code] = r.value
    usd: dict[date, float] = {}
    for r in db.scalars(select(MacroSeries).where(MacroSeries.code == "usdkzt", MacroSeries.source == "nbk")):
        day = add_months(r.as_of, 1) - timedelta(days=1)
        if day < as_of and r.as_of.replace(day=1) < as_of.replace(day=1):
            usd[day] = r.value
    for r in db.scalars(select(FxRateHistory).where(FxRateHistory.currency == "USD", FxRateHistory.rate_date <= as_of)):
        usd[r.rate_date] = r.rate
    return Macro({m: v for m, v in cpi.items() if "cpi" in v}, usd)


def prepare(db: Session, as_of: date) -> tuple[Macro | None, Used]:
    """(macro for the forecast, what was used). `None` when the switch is off or neither series is fresh enough."""
    cfg = settings(db)
    used = Used(enabled=bool(cfg["macro.forecast"]))
    macro = load(db, as_of)
    if macro.cpi:
        m = max(macro.cpi)
        used.cpi_month, used.cpi_published, used.cpi = m, published(m), macro.cpi[m].get("cpi")
        if (as_of - used.cpi_published).days > cfg["macro.cpi_max_age_days"]:
            used.reasons.append(f"инфляция за {m:%m.%Y} опубликована давно (больше {int(cfg['macro.cpi_max_age_days'])} дн.)")
            macro = Macro({}, macro.usd)
        else:
            used.cpi_used = True
    else:
        used.reasons.append("нет официального ряда инфляции")
    if macro.usd:
        d = max(macro.usd)
        used.fx_date, used.fx = d, macro.usd[d]
        if (as_of - d).days > cfg["macro.fx_max_age_days"]:
            used.reasons.append(f"курс на {d:%d.%m.%Y} устарел (больше {int(cfg['macro.fx_max_age_days'])} дн.)")
            macro = Macro(macro.cpi, {})
        else:
            used.fx_used = True
    else:
        used.reasons.append("нет официального курса")
    if not used.enabled:
        return None, used
    return (macro if (used.cpi_used or used.fx_used) else None), used
