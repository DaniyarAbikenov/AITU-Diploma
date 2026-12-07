"""Builds catalog.json from research/scenarios-catalog.md (the list of 500 scenarios written outside the app).

    python -m app.scenario_catalog build [path-to-md]

What comes from the source file as it is: number, title, type, the conditions text, the impact text with its arrows,
the expert prevalence, the asterisk (a specialist is needed) and the notes of each category.
What this module adds, all of it readable here and nowhere else:
  * `requires`: profile tags the scenario needs (TAGS), by category and per number (REQUIRES);
  * `impact`: the impact text split into areas and directions;
  * `calc`: parameters the user types and the effects they produce, for the few scenarios that can be modelled
    honestly (CALC). No number in this file is an assumption about money: every amount of an effect is a parameter.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parents[2] / "research" / "scenarios-catalog.md"
OUT = HERE / "catalog.json"

KIND = {"Opportunity": "opportunity", "Shock": "shock", "Decision": "decision", "Macro": "macro"}
PREVALENCE = {"Массовый": "mass", "Распространённый": "common", "Нишевый": "niche"}

# ---- profile tags: what the app can know (auto) and what the person ticks themselves
TAGS = [
    ("job", "Есть работа", True), ("free_time", "Есть свободное время", False),
    ("prof_skills", "Профессиональные навыки", False), ("home_skills", "Бытовые навыки и ремесло", False),
    ("car", "Автомобиль", True), ("vehicle", "Другой транспорт или спецтехника", False),
    ("realty", "Жильё в собственности", True), ("commercial", "Гараж, парковка, нежилое помещение", False),
    ("land", "Земля, огород, дача", False), ("animals", "Животные и подсобное хозяйство", False),
    ("equipment", "Техника и оборудование", False), ("things", "Неиспользуемые вещи", False),
    ("savings", "Свободные деньги или накопления", True), ("investments", "Инвестиции", False),
    ("debt", "Кредиты и рассрочки", True), ("mortgage", "Ипотека", False), ("renter", "Снимаю жильё", True),
    ("family", "Семья", False), ("children", "Дети", False), ("student", "Студент", False),
    ("business", "Свой бизнес", False), ("audience", "Аудитория или блог", False), ("rural", "Живу в селе", False),
    ("pensioner", "Пенсионер", False),
]

# default tags of a whole category (number of the category → tags), then per scenario number
CATEGORY_REQUIRES = {1: ["job"], 2: ["free_time"], 3: ["prof_skills"], 4: ["home_skills"], 5: ["car"], 6: ["vehicle"],
                     7: ["realty"], 8: ["commercial"], 9: ["land"], 10: ["animals"], 11: ["equipment"], 12: ["equipment"],
                     13: ["things"], 15: ["prof_skills"], 17: ["savings"]}
REQUIRES = {
    # 2: a student, not just free time
    44: ["student"],
    # 3: the shocks and the pricing of a freelancer need the same skills
    # 4: a profession, not a hobby
    93: ["prof_skills"], 94: ["prof_skills"], 95: ["prof_skills"], 100: ["prof_skills"],
    # 5
    116: ["savings"], 117: [], 128: ["car", "prof_skills"],
    # 6
    142: [],
    # 7
    153: ["savings"], 154: ["land"], 165: ["renter"],
    # 9
    197: ["savings"],
    # 10
    213: ["free_time"], 214: [], 215: ["home_skills"], 216: [],
    # 11
    223: ["prof_skills"], 224: ["prof_skills"], 225: ["prof_skills"], 226: ["prof_skills"], 237: ["things"],
    238: ["things"], 239: [], 241: [], 242: [],
    # 12
    257: ["business"],
    # 14: starting out is open to anyone, running a business needs one
    **{n: [] for n in range(271, 280)}, 281: [], 282: [], **{n: ["business"] for n in range(280, 296) if n not in (281, 282)},
    # 15
    296: ["audience"], 297: ["audience"], 299: ["audience"], 305: ["audience"], 308: ["audience"],
    # 16
    **{n: [] for n in range(309, 323)}, 313: ["student"], 314: ["student"], 316: ["job"], 317: ["student"],
    318: ["student"], 320: ["student"],
    # 17
    323: [], 337: ["investments"], 338: ["investments"], 339: ["investments"], 340: ["investments"], 341: ["investments"],
    # 18
    **{n: [] for n in range(345, 371)}, 350: ["mortgage"], 355: ["mortgage"],
    **{n: ["debt"] for n in (351, 352, 353, 354, 356, 357, 358, 359, 360, 361, 366, 367, 368, 369, 370)},
    # 19
    **{n: [] for n in range(371, 399)}, 381: ["realty"], 390: ["renter"], 392: ["renter"],
    # 20
    **{n: [] for n in range(399, 426)}, 400: ["family"], 401: ["family"], 402: ["family"], 403: ["family"], 407: ["family"],
    408: ["job"], 411: ["children"], 412: ["children"], 413: ["children"], 414: ["children"], 415: ["children"],
    416: ["children"], 417: ["children"], 418: ["family"], 419: ["family"], 420: ["children"], 421: ["family"],
    425: ["family"],
    # 21
    **{n: [] for n in range(426, 438)}, 426: ["job"], 433: ["job"], 436: ["job"], 437: ["job"],
    # 22
    **{n: [] for n in range(438, 453)}, 438: ["job"], 441: ["children"], 442: ["children"], 443: ["children"],
    447: ["family"], 448: ["family"], 449: ["children"], 451: ["renter"],
    # 23
    **{n: [] for n in range(453, 465)}, 453: ["student"], 454: ["pensioner"], 458: ["rural"],
    # 24
    **{n: [] for n in range(465, 471)}, 466: ["pensioner"], 470: ["pensioner"],
    # 25
    **{n: [] for n in range(471, 477)}, 473: ["realty"], 474: ["car"],
    # 26-28
    **{n: [] for n in range(477, 501)}, 480: ["free_time"], 481: ["free_time"], 482: ["free_time"],
}
# pension and the financial products outside category 17 that get the «modelling, not a recommendation» line
INVESTMENT_EXTRA = {275, 276, 289, 467, 470}
INVESTMENT_CATEGORY = 17
# scenarios the source lists as overlapping: they are not independent, so their effects must not be added up
OVERLAPS = [(1, 2, 4), (26, 27), (61, 62, 63, 64), (101, 106, 109), (120, 121), (407, 408, 409, 410),
            (101, 102), (143, 144), (351, 352), (450, 451), (18, 19), (495, 496)]

# ---- impact text → areas and directions
ARROW = {"↑": "up", "↓": "down", "↕": "both"}
AREAS = [("income", r"доход|выручк|поступлен|стипенд|пособи|выплат|вознагражд"),
         ("debt", r"долг|кредит|задолжен|обязательств"),
         ("liquidity", r"ликвидн|денежные средства|доступност"),
         ("assets", r"актив|имуществ|накоплен|резерв|портфел|вложен|капитал"),
         ("expense", r"расход|затрат|издерж|нагрузк|себестоим|платёж|платеж|налог|потреблен|переплат|покупательн")]


def impact_of(text: str) -> list[dict]:
    out = []
    for part in re.split(r";", text):
        part = part.strip()
        m = re.search(r"[↑↓↕]", part)
        direction = ARROW[m.group()] if m else None
        low = part.lower()
        hits = [a for a, rx in AREAS if re.search(rx, low)]
        # "Долг и платежи ↑": the first noun fixes the area; "Доход и расходы ↑": both
        if len(hits) > 1 and not re.search(r" и ", low):
            hits = hits[:1]
        for a in hits or ["other"]:
            if not any(x["area"] == a and x["dir"] == direction for x in out):
                out.append({"area": a, "dir": direction})
    return out


# ---- scenarios that can be calculated: every amount is typed by the user
def P(key, label, unit, lo=0, hi=None, required=True, hint=None, default_from=None):
    d = {"key": key, "label_ru": label, "unit": unit, "min": lo, "max": hi, "required": required}
    if hint:
        d["hint_ru"] = hint
    if default_from:
        d["default_from"] = default_from
    return d


P_DELAY = lambda: P("delay", "Через сколько месяцев начнётся", "months", 0, 60, False, "Пусто: с этого месяца")  # noqa: E731
P_MONTHS_OPT = lambda: P("months", "Сколько месяцев длится", "months", 1, 60, False, "Пусто: до конца расчёта")  # noqa: E731
EXPENSE_NOTE = "Расчёт берёт ваши данные из приложения (деньги на счетах, обязательные расходы, подтверждённый доход)."
NET = "Вводите сумму, которую получаете на руки: налоги и взносы расчёт не вычитает."


def eff(target, change, period, params, label, sign=1, factor=1.0, fixed=None, months="months", delay="delay", after=False):
    e = {"target": target, "change": change, "period": period, "label": label, "sign": sign}
    if after:
        e["after_duration"] = True
    if fixed is not None:
        e["fixed"] = fixed
    else:
        e["params"], e["factor"] = params, factor
    if months:
        e["duration_param"] = months
    if delay:
        e["delay_param"] = delay
    return e


CALC = {
    1: dict(scope=["income"], params=[P("raise", "Прибавка к зарплате, ₸ в месяц", "kzt", 0, 1e9, hint=NET), P_DELAY()],
            effects=[eff("income", "add", "month", ["raise"], "Прибавка к зарплате", months=None)],
            assumptions=["Прибавка идёт до конца расчёта.", NET]),
    8: dict(scope=["income"], params=[P("bonus", "Сумма премии, ₸", "kzt", 0, 1e9, hint=NET), P_DELAY()],
            effects=[eff("income", "add", "once", ["bonus"], "Годовая премия", months=None)],
            assumptions=["Премия приходит один раз.", NET]),
    15: dict(scope=["income"], params=[P("cut", "На сколько процентов ниже доход", "percent", 0, 100), P_MONTHS_OPT(), P_DELAY()],
             effects=[eff("income", "scale", "month", ["cut"], "Снижение зарплаты", sign=-1, factor=0.01)],
             assumptions=["Если источник не выбран, снижается весь подтверждённый и ожидаемый доход; если выбран, только он."]),
    18: dict(scope=["income"], params=[P("months", "Сколько месяцев без работы", "months", 1, 60), P_DELAY()],
             effects=[eff("income", "remove", "month", None, "Работы нет", fixed=1.0)],
             assumptions=["Если источник не выбран, пропадает весь доход, если выбран, только он; расходы остаются.",
                          "Пособие и выходное не входят: добавьте их отдельными сценариями «подработка» или вручную."]),
    21: dict(scope=["income"], params=[P("months", "Сколько месяцев длится отпуск", "months", 1, 60), P_DELAY()],
             effects=[eff("income", "remove", "month", None, "Отпуск без сохранения зарплаты", fixed=1.0)],
             assumptions=["Если источник не выбран, пропадает весь доход, если выбран, только он; расходы остаются."]),
    26: dict(params=[P("extra", "Дополнительный доход, ₸ в месяц", "kzt", 0, 1e9, hint=NET), P_MONTHS_OPT(), P_DELAY()],
             effects=[eff("income", "add", "month", ["extra"], "Дополнительная работа")],
             assumptions=[NET, "Расходы на дорогу и питание в расчёт не входят: вычтите их из суммы сами."]),
    118: dict(params=[P("repair", "Сумма ремонта и штрафов, ₸", "kzt", 0, 1e9), P_DELAY()],
              effects=[eff("expense", "add", "once", ["repair"], "Ремонт после ДТП", months=None)],
              assumptions=["Платёж один, из ваших денег; страховая выплата не учитывается."]),
    122: dict(params=[P("fuel", "Сколько тратите на топливо в месяц, ₸", "kzt", 0, 1e9, hint="Подставлены траты в категории «Транспорт» за 30 дней: там не только топливо, поправьте сумму", default_from="transport_month"),
                      P("growth", "На сколько процентов дорожает топливо", "percent", 0, 1000), P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("expense", "add", "month", ["fuel", "growth"], "Подорожание топлива", factor=0.01)],
              assumptions=["Расход растёт на долю от вашей суммы на топливо; расход топлива в литрах не меняется."]),
    143: dict(params=[P("rent", "Арендная плата, ₸ в месяц", "kzt", 0, 1e9, hint="С учётом простоя, на руки; подставлена аренда из «Имущества»", default_from="rent_income_month"),
                      P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("income", "add", "month", ["rent"], "Аренда квартиры")],
              assumptions=["Налоги, простой и расходы на содержание не вычитаются: введите сумму после них.",
                           "Сдача не меняет оценку жилья в «Запасе прочности»."]),
    325: dict(scope=["account"], params=[P("principal", "Сумма на депозите, ₸", "kzt", 0, 1e12, hint="Подставлены доступные деньги выбранного счёта", default_from="savings_available"),
                      P("rate", "Ставка, % годовых", "percent", 0, 100, hint="Ставку вводите вы: приложение её не знает"),
                      P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("expense", "add", "once", ["principal"], "Деньги ушли на депозит (недоступны)", months=None),
                       eff("income", "add", "month", ["principal", "rate"], "Проценты по депозиту", factor=0.01 / 12),
                       eff("income", "add", "once", ["principal"], "Возврат вклада", after=True)],
              assumptions=["Простые проценты раз в месяц, без капитализации и налога.",
                           "Деньги на срок вклада недоступны: они уходят из свободных денег в начале и возвращаются в конце срока. "
                           "Если срок пуст, вклад не возвращается в расчётный период. Досрочное снятие не моделируется.",
                           "Это моделирование последствий, не рекомендация."]),
    346: dict(params=[P("payment", "Ежемесячный платёж по рассрочке, ₸", "kzt", 0, 1e9),
                      P("months", "На сколько месяцев рассрочка", "months", 1, 120),
                      P("down", "Первый взнос, ₸", "kzt", 0, 1e9, False, "Пусто: без взноса"), P_DELAY()],
              effects=[eff("debt", "add", "month", ["payment"], "Платёж по рассрочке"),
                       eff("expense", "add", "once", ["down"], "Первый взнос", months=None)],
              assumptions=["Платёж идёт до конца срока рассрочки.", "Сама покупка в расчёт не входит: учтены только платежи."]),
    386: dict(params=[P("saving", "Сколько вы тратите на них, ₸ в месяц", "kzt", 0, 1e9, hint="Подставлены подписки из обязательных платежей", default_from="subscriptions_month"), P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("expense", "add", "month", ["saving"], "Отменённые подписки", sign=-1)],
              assumptions=["Экономия равна указанной сумме: её не проверяют по вашим операциям."]),
    428: dict(params=[P("cost", "Стоимость лечения, ₸", "kzt", 0, 1e9), P_DELAY()],
              effects=[eff("expense", "add", "once", ["cost"], "Операция и лечение", months=None)],
              assumptions=["Платёж один; выплаты ОСМС и страховки не учитываются: вычтите их из суммы.",
                           "Потеря дохода во время болезни здесь не считается: смоделируйте её сценарием «потеря работы» или «отпуск»."]),
    495: dict(params=[P("infl", "Насколько растут цены, %", "percent", 0, 1000), P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("expense", "scale", "month", ["infl"], "Рост цен", factor=0.01)],
              assumptions=["Дорожают ваши обычные траты (продукты, услуги, коммунальные, подписки); платежи по кредитам и рассрочкам "
                           "фиксированы и не растут; доход не индексируется."]),
    496: dict(params=[P("change", "Как меняется курс валюты к тенге, % (минус: курс падает)", "percent", -90, 1000,
                        hint="Рост курса: тенге слабее. Считается по вашей нетто-позиции в этой валюте"),
                      P("pass", "Какая доля трат в тенге следует за курсом, %", "percent", 0, 100, False,
                        "Подставлена доля по категориям ваших трат (оценка по категориям, не данные рынка)", "fx_pass_through"),
                      P_MONTHS_OPT(), P_DELAY()],
              effects=[{**eff("fx", "scale", "month", ["change"], "Курс валюты", factor=0.01), "pass_param": "pass"}],
              assumptions=["Валюту (доллар, евро, рубль) выбираете вы. Деньги на счетах, доход и платежи в этой валюте пересчитываются "
                           "в тенге: рост курса помогает, если валюты на счетах и в доходе больше, чем платежей и трат в ней.",
                           "Цены в тенге следуют за курсом только на указанную долю повседневных трат; доход в тенге не индексируется.",
                           "Замороженные деньги дорожают тоже, но потратить их до конца срока нельзя: в расчёт они не входят.",
                           "Курс меняется скачком в начале и держится весь срок; прогноза курса здесь нет."]),
    499: dict(params=[P("utilities", "Сколько платите за коммунальные услуги, ₸ в месяц", "kzt", 0, 1e9, hint="Подставлены коммунальные платежи из обязательных", default_from="utilities_month"),
                      P("growth", "На сколько процентов растут тарифы", "percent", 0, 1000), P_MONTHS_OPT(), P_DELAY()],
              effects=[eff("expense", "add", "month", ["utilities", "growth"], "Рост тарифов", factor=0.01)],
              assumptions=["Расход растёт на долю от вашей суммы; потребление не меняется."]),
}

JUNK = re.compile(r"^(GOV\.KZ|Enbek|enpf\.kz|Электронное правительство Республики Казахстан)\+\d+$")


def parse(md: str) -> dict:
    cats, rows = [], []
    cur = None
    for line in md.splitlines():
        if line.startswith("3. Итоговый анализ"):
            break
        m = re.match(r"^Категория (\d+)\. (.+)$", line)
        if m:
            cur = {"no": int(m.group(1)), "title_ru": m.group(2).strip(), "notes": []}
            cats.append(cur)
            continue
        if cur is None:
            continue
        cells = line.split("\t")
        if re.match(r"^\d+$", cells[0]) and len(cells) == 6:
            rows.append((cur["no"], cells))
        elif line.strip() and not line.startswith("№\t") and not JUNK.match(line.strip()):
            cur["notes"].append(line.strip())
    return {"categories": cats, "rows": rows}


def record(cat: dict, cells: list[str]) -> dict:
    no = int(cells[0])
    raw_title = cells[1].strip()
    needs = raw_title.endswith("*")
    title = raw_title.rstrip("*").strip()
    cno = cat["no"]
    rec = {
        "id": f"cat-{no:03d}", "no": no, "catalog": True, "category_no": cno, "category": cat["title_ru"],
        "title_ru": title, "kind": KIND[cells[2].strip()],
        "requires": CATEGORY_REQUIRES.get(cno, []) if no not in REQUIRES else REQUIRES[no],
        "conditions_ru": cells[3].strip(), "impact_ru": cells[4].strip(), "impact": impact_of(cells[4]),
        "prevalence": PREVALENCE[cells[5].strip()], "prevalence_ru": cells[5].strip(),
        "needs_specialist": needs, "effects": [],
    }
    if needs:
        rec["specialist"] = ["financial"] if cno == INVESTMENT_CATEGORY else ["legal", "tax"]
    if cno == INVESTMENT_CATEGORY or no in INVESTMENT_EXTRA:
        rec["investment_disclaimer"] = True
    group = sorted({n for g in OVERLAPS if no in g for n in g} - {no})
    if group:
        rec["overlaps"] = [f"cat-{n:03d}" for n in group]
    rec["calc"] = CALC.get(no)
    if rec["calc"]:
        raw = rec["calc"]
        rec["calc"] = {"params": raw["params"], "effects": raw["effects"], "assumptions_ru": raw["assumptions"]}
        if raw.get("scope"):
            rec["calc"]["scope"] = raw["scope"]
    return rec


def build(src: Path = SOURCE, out: Path = OUT) -> dict:
    parsed = parse(src.read_text(encoding="utf-8"))
    cats = {c["no"]: c for c in parsed["categories"]}
    recs = [record(cats[cno], cells) for cno, cells in parsed["rows"]]
    data = {
        "version": 1,
        "source": "research/scenarios-catalog.md",
        "prevalence_note_ru": "Распространённость — экспертная качественная оценка применимости сценария, а не статистика и не вероятность события.",
        "categories": [{"no": c["no"], "title_ru": c["title_ru"], "note_ru": " ".join(c["notes"])} for c in parsed["categories"]],
        "tags": [{"id": t, "label_ru": label, "auto": auto} for t, label, auto in TAGS],
        "scenarios": recs,
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return data


if __name__ == "__main__":
    d = build(Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE)
    print(f"{len(d['scenarios'])} scenarios, {sum(1 for s in d['scenarios'] if s['calc'])} with a calculation")
