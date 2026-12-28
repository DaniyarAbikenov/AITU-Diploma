"""The list of functions an administrator can switch without a release (/admin -> «Функции»).

The list is code, the state is data: the value of a feature is the system variable `feature.<key>` with its versions
(services/features.py). A feature nobody has touched works as `default` says, so an empty or broken value never takes the
site down. A new function that should be switchable is one more line here plus `gate(...)` on its router."""
from dataclasses import dataclass

PREFIX = "feature."
GROUPS = {"sections": "Разделы меню", "overview": "Экран «Обзор»", "functions": "Функции", "service": "Сайт целиком"}
AUDIENCES = ("all", "admins", "users")
SMART, STATIC = "smart", "static"


@dataclass(frozen=True)
class Feature:
    key: str
    group: str
    title: str
    about: str = ""
    default: bool = True
    risky: bool = False  # switching it needs the administrator's password again
    audience: bool = True  # may be shown to administrators or to chosen people only
    choices: tuple[tuple[str, str], ...] = ()  # a choice between variants instead of on and off; the first is the default
    text: bool = False  # carries words for the visitors
    tabs: tuple[str, ...] = ()  # the views of the navigator that close with it


FEATURES: tuple[Feature, ...] = (
    Feature("section.home", "sections", "Обзор", "Без него сайт открывается на первом включённом разделе.", risky=True,
            tabs=("home",)),
    Feature("section.plan", "sections", "План",
            "Здесь подтверждают доходы и платежи: без раздела новые люди не смогут их добавить, и лимит будет неполным.",
            risky=True, tabs=("month", "dates", "payments", "forecast", "plan", "calendar", "debts")),
    Feature("section.transactions", "sections", "Операции", "Вместе с разделом закрывается и загрузка выписок с него.",
            risky=True, tabs=("transactions",)),
    Feature("section.goals", "sections", "Цели", "Цели и взносы сохраняются и дальше учитываются в лимите.", risky=True,
            tabs=("goals",)),
    Feature("section.quests", "sections", "Мой путь", "Накопленный опыт сохраняется. Скрыт с декабря 2026 года.", default=False, risky=True,
            tabs=("quests",)),

    Feature("overview", "overview", "Как показывать «Обзор»",
            "Умный: блоки и вид лимита зависят от ситуации человека. Статичный: один и тот же набор блоков у всех.",
            audience=False, choices=((SMART, "Умный"), (STATIC, "Статичный"))),

    Feature("imports", "functions", "Загрузка выписок", "Уже загруженные операции остаются."),
    Feature("imports_local", "functions", "Разбор выписок на устройстве",
            "Выписка читается в браузере, на сервер уходят только операции. Выключено, пока не проверено на телефонах.",
            default=False),
    Feature("assistant", "functions", "Ассистент «Спросить»"),
    Feature("savings_start", "functions", "С чего начать экономить", "Вместе с еженедельным уведомлением.",
            tabs=("savings",)),
    Feature("challenge", "functions", "Челлендж недели", "Вместе с напоминаниями о нём."),
    Feature("compare", "functions", "Сравнить два варианта"),
    Feature("month_story", "functions", "Итоги месяца"),
    Feature("survey", "functions", "Опрос о тратах"),
    Feature("personal_inflation", "functions", "Личная инфляция"),
    Feature("rates_widget", "functions", "Курс валют в шапке"),
    Feature("spend_strategy", "functions", "Стратегия трат", "Скрыта с декабря 2026 года.", default=False),

    Feature("registration", "service", "Регистрация новых людей", "Вход для тех, кто уже зарегистрирован, не меняется.",
            risky=True, audience=False, text=True),
    Feature("announcement", "service", "Объявление на сайте", "Полоса вверху всех страниц.", default=False, audience=False,
            text=True),
    Feature("maintenance", "service", "Режим обслуживания",
            "Все, кроме администраторов, видят только сообщение. Войти администратору можно.", default=False, risky=True,
            audience=False, text=True),
)
BY_KEY = {f.key: f for f in FEATURES}
SECTIONS = tuple(f.key for f in FEATURES if f.group == "sections")
