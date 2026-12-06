"""One registry of the numbers the interface shows: what each is, in plain words, and where its data comes from.

The text here is the only place a definition lives: the hover card, the «Откуда это число» page, the FAQ and the
model label read it from `GET /api/v1/explain`. A number with `param` belongs to one object (an account, a goal):
its trace is asked with `?ref=<id>`.
"""
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class NumberDef:
    id: str
    title: str  # the name the user sees
    summary: str  # one sentence for the hover card
    formula: str  # the rule in plain words
    sources: tuple[str, ...]  # kinds of data it is built from, in the user's words
    unit: str  # money | days | points
    param: str | None = None  # account | goal: the object the number belongs to
    tab: str = "home"  # where the number is shown
    wave: int = 1  # rollout order, see research/number-cards-design.md
    how: tuple[str, ...] = field(default_factory=tuple)  # how to get the inputs right when they are missing


DEFS: tuple[NumberDef, ...] = (
    NumberDef(
        "safe_daily", "Можно тратить в день",
        "Сколько можно тратить каждый день до ближайшей выплаты, не залезая в платежи и свои нужды.",
        "Свободные деньги = деньги на текущих счетах и наличные − отложенное. Из них вычитаются подтверждённые платежи "
        "и ежедневные нужды в тот день, когда они наступают. Лимит — самый скромный из дней горизонта: остаток на этот "
        "день, поделённый на число дней до него, округлённый вниз до целого тенге.",
        ("Остатки текущих счетов и наличных", "Подтверждённые платежи и плановые расходы", "Ежедневные потребности",
         "Подтверждённые выплаты дохода (граница горизонта)", "Подтверждённые распределения зарплаты"),
        "money", tab="home",
        how=("Укажите остаток каждого счёта в «Профиль → Ваши счета».", "Подтвердите платежи и выплаты в «План → Платежи и доходы».",
             "Добавьте ежедневные нужды в «Профиль»."),
    ),
    NumberDef(
        "account_balance", "Остаток по счёту",
        "Сколько денег на счёте сейчас: последний известный остаток и ручные операции после него.",
        "Остаток = последний известный остаток (из выписки или введённый вручную) + операции, добавленные вручную после его "
        "даты. Операции из выписки уже учтены в остатке выписки. Замороженная часть депозита входит в остаток, но не в доступные деньги.",
        ("Остаток из выписки или введённый вами", "Операции, добавленные вручную", "Курс НБ РК для валютных счетов"),
        "money", param="account", tab="home",
        how=("Загрузите свежую выписку или укажите остаток на дату в «Профиль → Ваши счета».",),
    ),
    NumberDef(
        "reserve_days", "Запас в днях",
        "На сколько дней хватит накоплений, если тратить только на обязательное.",
        "Запас в днях = доступные деньги на накопительных счетах и депозитах × 30 ÷ обязательные расходы месяца, округлено вниз. "
        "Замороженные депозиты не входят.",
        ("Накопительные счета и депозиты (доступная часть)", "Обязательные расходы месяца: платежи, плановые статьи и нужды"),
        "days", tab="home",
        how=("Добавьте накопительный счёт или депозит.", "Укажите платежи и ежедневные нужды, либо задайте обязательные расходы вручную в «Профиль → Основа плана»."),
    ),
    NumberDef(
        "goal_saved", "Накоплено на цель",
        "Сколько уже отложено на цель: начальная сумма и все взносы.",
        "Накоплено = сумма, указанная при создании цели + взносы. Взнос — это перевод между вашими счетами, привязанный к цели, "
        "или запись «по слову». Если перевод изменили или удалили, сумма пересчитывается.",
        ("Сумма при создании цели", "Переводы между своими счетами, привязанные к цели", "Записи «по слову»"),
        "money", param="goal", tab="goals",
        how=("Нажмите «Пополнить» на цели.",),
    ),
)
BY_ID = {d.id: d for d in DEFS}


def public(d: NumberDef) -> dict:
    out = asdict(d)
    out["sources"], out["how"] = list(d.sources), list(d.how)
    return out
