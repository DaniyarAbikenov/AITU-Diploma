"""Decision tree after a shock: the moves a person's own resources allow, combined step by step.

The shock is a scenario of the catalogue with the values the person typed. A move exists only when the data shows the
resource (a car, a home, a rent payment, subscriptions) or the person marked it (free evenings). An amount comes from,
in this order: what the person typed, their own data, the admin's system variables, the stress module's reference
(`stress.options`, `liquidity.*`, with its «temporary» mark). A move with no amount from any of them is not invented:
it is listed as one that waits for a number. The money model is the stress module's, without chance (middle values).

System variables read here (all optional):
  `benefit.unemployment` = {amountMonth | incomeSharePct, months, startDelayMonths}
  `tree.eveningJob` = {incomeMonth, startDelayMonths}
"""
from dataclasses import dataclass, field

from app.insights.snapshot import Snapshot
from app.models import ScenarioEntry
from app.scenario_catalog import calc, defaults, service
from app.services import plan_money as pm
from app.services import sysvars
from app.stress import engine
from app.stress import service as stress

INPUTS = ("benefit_amount", "benefit_months", "cut_amount", "evening_amount", "new_rent")
JOB_LOSS = ("cat-018",)  # shocks after which an unemployment benefit is a move
MAX_NODES = 400


@dataclass
class Move:
    id: str
    title: str
    effects: list[engine.Effect]
    monthly: int  # tiyn a month it adds to the flow
    once: int = 0  # tiyn it brings once
    delay: int = 0  # months before the money comes
    note: str = ""
    temporary: bool = False  # the number is a placeholder of the reference
    specialist: bool = False
    irreversible: bool = False
    needs: tuple[str, ...] = ()  # moves that must be taken before
    excludes: tuple[str, ...] = ()
    months: int | None = None  # how long the money comes; None: to the end


def _kzt(minor: float) -> str:
    return f"{round(minor / 100):,}".replace(",", " ")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v >= 0


def _flow_move(mid: str, title: str, minor: int, delay: int, months: int | None = None, expense: bool = False, **kw) -> Move:
    eff = engine.Effect("expense" if expense else "income", "add", -minor if expense else minor, "month", months, delay)
    return Move(mid, title, [eff], minor, delay=delay, months=months, **kw)


def moves_of(b: stress.Base, shock_id: str, tags: list[str], inputs: dict) -> tuple[list[Move], list[dict]]:
    """(moves in the order they are combined, moves that wait for a number or a mark)."""
    s, cfg = b.s, b.cfg
    extra = set(inputs) - set(INPUTS)
    if extra:
        raise calc.ParamError(f"Неизвестные параметры: {', '.join(sorted(extra))}")
    typed = {k: v for k, v in inputs.items() if v is not None}
    if any(not _num(v) or v > 1e12 for v in typed.values()):
        raise calc.ParamError("Суммы и сроки: числа не меньше нуля")
    out: list[Move] = []
    waiting: list[dict] = []

    def wait(mid: str, title: str, why: str, fields: tuple[str, ...] = ()):
        waiting.append({"id": mid, "title": title, "why": why, "inputs": list(fields)})

    def tenge(key: str) -> int | None:
        v = typed.get(key)
        return None if v is None or v <= 0 else round(v * 100)

    if shock_id in JOB_LOSS:
        ref = sysvars.get(s.db, "benefit.unemployment")
        ref = ref if isinstance(ref, dict) else {}
        amount, source = tenge("benefit_amount"), "ваша цифра"
        if amount is None and _num(ref.get("amountMonth")):
            amount, source = round(ref["amountMonth"] * 100), "из справочника"
        elif amount is None and _num(ref.get("incomeSharePct")) and b.mean_income_minor() > 0:
            amount, source = round(b.mean_income_minor() * ref["incomeSharePct"] / 100), "доля дохода из справочника"
        months = int(typed.get("benefit_months") or (ref.get("months") if _num(ref.get("months")) else 0) or 0)
        if amount and months:
            delay = int(ref["startDelayMonths"]) if _num(ref.get("startDelayMonths")) else 0
            out.append(_flow_move("benefit", "Пособие по безработице", amount, delay, months, specialist=True,
                                  note=f"{source}, {months} мес.; право на выплату проверьте сами"))
        else:
            wait("benefit", "Пособие по безработице", "Нужны сумма в месяц и срок выплаты: в справочнике их нет",
                 ("benefit_amount", "benefit_months"))

    subs = defaults.of(s, "subscriptions_month", 1.0)
    if subs:
        out.append(_flow_move("subs", "Отменить подписки", round(subs * 100), 0, expense=True, note=defaults.REASONS["subscriptions_month"]))
    cut = tenge("cut_amount")
    if cut:
        out.append(_flow_move("cut", "Сократить расходы", cut, 0, expense=True, note="ваша цифра"))
    else:
        wait("cut", "Сократить расходы", "Введите, на сколько в месяц готовы урезать траты", ("cut_amount",))

    assets = {k: max((a for a in b.assets if a.kind == k), key=lambda a: a.value_minor, default=None)
              for k in ("vehicle", "property")}
    car, home = assets["vehicle"], assets["property"]
    free = "free_time" in tags

    ref = sysvars.get(s.db, "tree.eveningJob")
    ref = ref if isinstance(ref, dict) else {}
    amount, source = tenge("evening_amount"), "ваша цифра"
    if amount is None and _num(ref.get("incomeMonth")):
        amount, source = round(ref["incomeMonth"] * 100), "из справочника"
    if not free:
        wait("evening", "Подработка по вечерам", "Отметьте «Есть свободное время», если вечера свободны")
    elif amount:
        delay = int(ref["startDelayMonths"]) if _num(ref.get("startDelayMonths")) else 0
        out.append(_flow_move("evening", "Подработка по вечерам", amount, delay, note=source, excludes=("taxi",)))
    else:
        wait("evening", "Подработка по вечерам", "Введите, сколько она приносит в месяц", ("evening_amount",))

    if car is not None:
        g = cfg["options"]["carGig"]
        if not free:
            wait("taxi", "Такси на своей машине", "Отметьте «Есть свободное время», если вечера свободны")
        else:
            keep = 1 - g["costsPctOfIncome"] / 100
            amount = round((g["incomeMonthMin"] + g["incomeMonthMax"]) / 2 * keep * 100)
            out.append(_flow_move("taxi", "Такси на своей машине", amount, int(g["startDelayMonths"]), excludes=("evening", "sell_car"),
                                  temporary="stress.options" in cfg["defaultsUsed"],
                                  note=f"выручка минус {g['costsPctOfIncome']:g}% на топливо и износ"))

    rent_now = sum(pm.ob_minor(s.db, o, s.month) for o in s.obligations if o.confirmed and o.kind == "rent" and o.active_in(s.month))
    renter = rent_now > 0
    if renter:
        new = round(typed.get("new_rent", 0) * 100)
        if new < rent_now:
            title = "Переехать в жильё дешевле" if new else "Переехать к друзьям или родным"
            out.append(_flow_move("move", title, rent_now - new, 1, expense=True,
                                  note=f"аренда сейчас {_kzt(rent_now)} ₸" + (f", станет {_kzt(new)} ₸" if new else ", станет 0 ₸")))
    elif home is not None:
        out.append(Move("move", "Переехать к друзьям или родным", [], 0, delay=1, note="освобождает своё жильё"))
    moved_first = () if renter else ("move",)  # an owner without a rent payment lives in the home

    if home is not None and not (home.produces_income and home.monthly_income_minor):
        o = cfg["options"]["rent"]
        gross = home.monthly_income_minor or home.value_minor * (o["yieldPctYearMin"] + o["yieldPctYearMax"]) / 2400
        amount = round(gross * (1 - o["vacancyPct"] / 100))
        own = bool(home.monthly_income_minor)
        out.append(_flow_move("rent_out", f"Сдать «{home.name}»", amount, int(o["startDelayMonths"]), needs=moved_first,
                              excludes=("sell_home",), specialist=True, temporary=not own and "stress.options" in cfg["defaultsUsed"],
                              note=("ваша ставка аренды" if own else "доходность от оценки") + f", простой {o['vacancyPct']:g}%"))
    for a, mid, title, needs, excludes in ((car, "sell_car", "Продать машину", (), ("taxi",)),
                                           (home, "sell_home", "Продать жильё", moved_first, ("rent_out",))):
        if a is None:
            continue
        item = stress.sale_item(cfg, a)
        net, delay = item.net_minor(), item.arrival_month - 1
        if net <= 0:
            continue
        lost = a.monthly_income_minor if a.produces_income and a.monthly_income_minor else 0
        eff = [engine.Effect("income", "add", net, "once", None, delay)]
        if lost:
            eff.append(engine.Effect("expense", "add", lost, "month", None, delay))
        out.append(Move(mid, title, eff, -lost, once=net, delay=delay, needs=needs, excludes=excludes, irreversible=True,
                        specialist=mid == "sell_home", temporary=f"liquidity.{a.kind}" in cfg["defaultsUsed"],
                        note=f"за вычетом скидки, комиссии и залога; деньги через {delay} мес."))
    return out, waiting


def shifted(m: Move, start: int) -> list[engine.Effect]:
    """The move's effects when its money starts in month `start` (1 = this one)."""
    d = start - 1
    return [engine.Effect(e.target, e.change, e.amount, e.period, e.duration, d, e.asset_type, e.currency) for e in m.effects]


@dataclass
class Sim:
    plan: engine.Plan
    shock: list[engine.Effect]
    horizon: int
    starts: dict = field(default_factory=dict)

    def effects(self, path: list[Move]) -> list[engine.Effect]:
        return self.shock + [e for m in path for e in shifted(m, self.starts.get(m.id, m.delay + 1))]

    def shock_month(self, wanted: int) -> int:
        """A month the shock is active in, as close after `wanted` as there is one."""
        act = [m for m in range(1, self.horizon + 1) if any(e.active(m) for e in self.shock)] or [1]
        return next((m for m in act if m >= wanted), act[-1])

    def result(self, path: list[Move]) -> dict:
        eff = self.effects(path)
        m = self.shock_month(max([self.starts.get(x.id, x.delay + 1) for x in path if x.monthly] or [1]))
        inc, exp, one = engine.month_flows(self.plan, [e for e in eff if e.period != "once"], m)
        flow = round(inc - exp - one)
        money = engine.series(self.plan, eff, self.horizon)
        gap = next((i for i in range(1, len(money)) if money[i] < 0), None)
        status = "gap" if gap is not None else "plus" if flow >= 0 else "holds"
        return {"flow": flow, "status": status, "gapMonth": gap, "endCash": money[-1]}


def _score(res: dict, path: list[Move]) -> tuple:
    """Better is bigger: no gap, then a later gap; keeping the property; fewer steps; a plus flow; more money left."""
    cls = res["status"] != "gap"
    return (cls, res["gapMonth"] or 0, -sum(m.irreversible for m in path), res["status"] == "plus", -len(path), res["endCash"])


def grow(sim: Sim, moves: list[Move], depth: int) -> tuple[dict, list[str]]:
    """The tree (a node per set of moves: they are combined in one order only) and the moves of the best node."""
    best: list = [None, []]
    count = [0]

    def node(path: list[Move], after: int) -> dict:
        res = sim.result(path)
        ids = [m.id for m in path]
        if path:
            score = _score(res, path)
            if best[0] is None or score > best[0]:
                best[0], best[1] = score, ids
        out = {"move": ids[-1] if ids else None, "path": ids, **res, "flow": res["flow"] / 100, "endCash": res["endCash"] / 100,
               "children": []}
        if len(path) >= depth or (path and res["status"] == "plus"):
            return out
        for i in range(after + 1, len(moves)):
            m = moves[i]
            if count[0] >= MAX_NODES or any(n not in ids for n in m.needs) or any(x in m.excludes for x in ids):
                continue
            if len(path) + 1 >= depth and not m.monthly and not m.once:
                continue  # a move that only opens others is no ending
            count[0] += 1
            out["children"].append(node(path + [m], i))
        return out

    return node([], -1), best[1]


def _move_out(m: Move) -> dict:
    return {"id": m.id, "title": m.title, "monthly": m.monthly / 100, "once": m.once / 100, "start": m.delay + 1,
            "months": m.months, "note": m.note, "temporary": m.temporary, "specialist": m.specialist, "irreversible": m.irreversible}


def build(s: Snapshot, rec: ScenarioEntry, req: service.Request, inputs: dict, depth: int, path: list[str] | None,
          starts: dict[str, int]) -> dict:
    prep = service.prepare(s, rec, req)
    b = stress.base_of(s)
    horizon = b.cfg["model"]["horizonMonths"]
    out = {"asOf": s.as_of.isoformat(), "shock": {"id": rec.id, "title": rec.title_ru}, "missing": b.missing,
           "horizonMonths": horizon, "cash": stress.major(b.cash_minor), "moves": [], "waiting": [], "tree": None,
           "best": [], "selected": None, "assumptions": rec.data["calc"]["assumptions_ru"]}
    if b.missing:
        return out
    moves, waiting = moves_of(b, rec.id, req.tags, inputs)
    shock = engine.draw(stress.with_pass_through(b, prep["effects"]), None)
    sim = Sim(b.plan(assets=False), shock, horizon)
    root, best = grow(sim, moves, depth)
    out.update(moves=[_move_out(m) for m in moves], waiting=waiting, tree=root, best=best)

    by_id = {m.id: m for m in moves}
    picked = best if path is None or any(x not in by_id for x in path) else path
    sim.starts = {k: min(max(int(v), by_id[k].delay + 1), horizon) for k, v in starts.items() if k in by_id}
    chosen = [by_id[x] for x in picked]
    res = sim.result(chosen)
    plain = engine.series(sim.plan, sim.effects([]), horizon)
    after = engine.series(sim.plan, sim.effects(chosen), horizon)
    gap = lambda money: next((i for i in range(1, len(money)) if money[i] < 0), None)  # noqa: E731
    active = [m for m in range(1, horizon + 1) if any(e.active(m) for e in shock)]
    out["selected"] = {
        "path": picked, "status": res["status"], "flow": res["flow"] / 100,
        "shock": {"from": active[0] if active else 1, "to": active[-1] if active else 1},
        "steps": [{"id": m.id, "start": sim.starts.get(m.id, m.delay + 1), "earliest": m.delay + 1,
                   "end": min(horizon, sim.starts.get(m.id, m.delay + 1) + m.months - 1) if m.months else horizon} for m in chosen],
        "money": {"without": [v / 100 for v in plain], "with": [v / 100 for v in after]},
        "gapWithout": gap(plain), "gapWith": gap(after)}
    return out
