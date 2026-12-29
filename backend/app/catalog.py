"""Static reference data: category taxonomy, scenario presets, obligation heuristics."""

# id, name, color token (frontend chart token), CPI series code, fx_sensitivity (expert estimate in [0, 1])
CATEGORIES: list[tuple[str, str, str, str | None, float]] = [
    ("food", "Продукты", "chart-1", "cpi_food", 0.25),
    ("cafe", "Кафе и доставка", "chart-2", "cpi_services", 0.10),
    ("transport", "Транспорт", "chart-3", "cpi_transport", 0.30),
    ("housing", "Жильё и ЖКУ", "chart-4", "cpi_housing", 0.0),
    ("credit", "Кредиты и рассрочки", "chart-5", None, 0.0),
    ("health", "Здоровье и красота", "chart-3", "cpi_health", 0.45),
    ("education", "Образование", "chart-4", "cpi_services", 0.15),
    ("shopping", "Покупки", "chart-2", "cpi_nonfood", 0.60),
    ("subscriptions", "Подписки и сервисы", "chart-1", "cpi_services", 0.90),
    ("leisure", "Досуг и путешествия", "chart-4", "cpi_services", 0.30),
    ("taxes", "Налоги и взносы", "chart-1", None, 0.0),
    ("finance", "Финансы и страхование", "chart-4", "cpi_services", 0.10),
    ("charity", "Благотворительность", "chart-2", None, 0.0),
    ("transfers", "Переводы", "chart-5", None, 0.0),
    ("savings", "Накопления", "chart-2", None, 0.0),
    ("income", "Доход", "chart-3", None, 0.0),
    ("other", "Другое", "chart-5", None, 0.0),
]

# Built-in categories renamed after they first shipped: {id: previous name}. A database that still has the old default name gets the new one.
RENAMED = {"health": "Здоровье"}

# Categories whose payments are modelled explicitly as obligations (not as variable spending).
FIXED_CATEGORIES = {"housing", "credit"}

# Necessary spending by default (SoT-015): what "hard saving" still pays for. The user may switch any category, built-in or
# own, in the category register (`CategoryPref.essential`); own categories start as "by choice". The one reader is
# services/categories.essential_ids. Утверждено владельцем, SoT-015.
ESSENTIAL = {"food", "transport", "housing", "health", "credit", "taxes", "education"}

# The category of an obligation that has none of its own, by its kind: its linked payments take it (services/matching).
OBLIGATION_CATEGORY = {"credit": "credit", "installment": "credit", "rent": "housing", "utility": "housing",
                       "subscription": "subscriptions", "tax": "taxes", "education": "education"}

# Keyword -> category. Lower-case substring match on the merchant string; first match wins.
KEYWORDS: list[tuple[str, str]] = [
    # own savings first: "Отбасы банк. Пополнение депозита" must not be read as income
    # Halyk: "Поступление на счет: <payer>" is salary or stipend, fees are prefixed by the parser
    ("поступление на счет", "income"), ("комиссия банка", "other"),
    ("пополнение депозита", "transfers"), ("депозит", "transfers"),
    ("зарплата", "income"), ("аванс", "income"), ("пополнение", "income"),
    ("рассрочка", "credit"), ("кредит", "credit"), ("loan", "credit"),
    ("аренда", "housing"), ("алсеко", "housing"), ("жку", "housing"), ("коммунал", "housing"), ("ерц", "housing"),
    ("казахтелеком", "housing"), ("қазақтелеком", "housing"), ("астана-энергосбыт", "housing"), ("тепло", "housing"),
    ("водоканал", "housing"), ("osi ", "housing"),
    # subscriptions and online services (mostly billed in USD)
    ("spotify", "subscriptions"), ("netflix", "subscriptions"), ("youtube", "subscriptions"), ("apple.com", "subscriptions"),
    ("yandex plus", "subscriptions"), ("яндекс плюс", "subscriptions"), ("openai", "subscriptions"), ("chatgpt", "subscriptions"),
    ("anthropic", "subscriptions"), ("claude", "subscriptions"), ("google*", "subscriptions"), ("google ", "subscriptions"),
    ("telegram", "subscriptions"), ("hostinger", "subscriptions"), ("lovable", "subscriptions"), ("github", "subscriptions"),
    ("notion", "subscriptions"), ("figma", "subscriptions"), ("cursor", "subscriptions"), ("ivi.ru", "subscriptions"),
    ("kinopoisk", "subscriptions"), ("beeline", "subscriptions"), ("kcell", "subscriptions"),
    ("tele2", "subscriptions"), ("altel", "subscriptions"),
    # cafe before food: "Coffee market" is a cafe
    ("glovo", "cafe"), ("wolt", "cafe"), ("yandex.eda", "cafe"), ("яндекс еда", "cafe"), ("chocofood", "cafe"),
    ("coffee", "cafe"), ("кофе", "cafe"), ("espresso", "cafe"), ("q-tea", "cafe"), (" tea", "cafe"), ("burger", "cafe"), ("kfc", "cafe"),
    ("pizza", "cafe"), ("пицц", "cafe"), ("dodo", "cafe"), ("restaurant", "cafe"), ("ресторан", "cafe"),
    ("кафе", "cafe"), ("cafe", "cafe"), ("coffe", "cafe"), ("stolovaya", "cafe"), ("столовая", "cafe"), ("canteen", "cafe"), ("food", "cafe"), ("doner", "cafe"), ("донер", "cafe"), ("sushi", "cafe"),
    ("суши", "cafe"), ("mokko", "cafe"), ("starbucks", "cafe"), ("bahandi", "cafe"), ("salam bro", "cafe"),
    ("школ", "education"), ("гимназ", "education"), ("лицей", "education"), ("университет", "education"),
    ("колледж", "education"), ("обучени", "education"), ("детский сад", "education"), ("детсад", "education"),
    ("логопед", "education"), ("репетитор", "education"), ("coursera", "education"), ("udemy", "education"),
    ("magnum", "food"), ("small", "food"), ("galmart", "food"), ("ramstore", "food"), ("супермаркет", "food"),
    ("freshmarket", "food"), ("market", "food"), ("маркет", "food"), ("anvar", "food"), ("arzan", "food"),
    ("minmax", "food"), ("лимон", "food"), ("продукт", "food"), ("toimart", "food"), ("metro", "food"),
    ("yandex go", "transport"), ("yandex.go", "transport"), ("яндекс go", "transport"), ("onay", "transport"),
    ("avtobys", "transport"), ("lrt", "transport"), ("проезд", "transport"), ("самокат", "transport"),
    ("jet.", "transport"), ("whoosh", "transport"), ("indriver", "transport"), ("азс", "transport"),
    ("helios", "transport"), ("qazaq oil", "transport"), ("sinooil", "transport"), ("такси", "transport"),
    ("парковк", "transport"), ("avtodrom", "transport"), ("автодром", "transport"),
    ("europharma", "health"), ("аптека", "health"), ("pharm", "health"), ("клиника", "health"), ("стоматолог", "health"),
    ("invitro", "health"), ("олимп", "health"),
    ("kaspi travel", "leisure"), ("aviata", "leisure"), ("air astana", "leisure"), ("fly arystan", "leisure"),
    ("cinema", "leisure"), ("кино", "leisure"), ("chaplin", "leisure"), ("kinopark", "leisure"), ("ticketon", "leisure"),
    ("steam", "leisure"), ("playstation", "leisure"), ("фитнес", "leisure"), ("fitness", "leisure"),
    ("kaspi магазин", "shopping"), ("wildberries", "shopping"), ("ozon", "shopping"), ("technodom", "shopping"),
    ("sulpak", "shopping"), ("mechta", "shopping"), ("e-teсh", "shopping"), ("e-tech", "shopping"), ("lamoda", "shopping"),
    ("flip.kz", "shopping"), ("hamply", "shopping"), ("baby", "shopping"),
    # places that used to fall into "other" (research/subcategories: merchant-seed-proposal)
    ("uber", "transport"), ("kino.kz", "leisure"), ("золотое яблоко", "shopping"), ("fix price", "shopping"),
    ("it university", "education"),
    ("перевод", "transfers"),
]

# Seed of the shared registry of merchant categories (services/merchant_hints.py, SoT-016): well-known merchants of
# Kazakhstan, every common spelling (Latin, Cyrillic, Kazakh), so a hint appears before five people have marked them.
# Only a hint in the review queue: the keyword list above still decides first. Mobile operators are subscriptions,
# home internet, TV and utilities are housing, as in the keyword list.
MERCHANT_SEED: dict[str, tuple[str, ...]] = {
    "subscriptions": (
        "Beeline", "Билайн", "Кар-Тел", "Kar-Tel", "Kcell", "Кселл", "Кцелл", "Activ", "Актив", "Tele2", "Теле2",
        "Altel", "Алтел", "Мобайл Телеком-Сервис", "Mobile Telecom-Service", "Izi", "Изи",
        "Netflix", "Нетфликс", "Spotify", "Спотифай", "Kinopoisk", "Кинопоиск", "ivi", "Иви",
    ),
    "housing": (
        "Казахтелеком", "Қазақтелеком", "Kazakhtelecom", "Kazakhtelekom", "Telecom KZ", "Телеком КЗ", "Megaline",
        "Мегалайн", "ID Net", "IDNet", "Айди Нет", "АйДиНет", "Alma TV", "Almatv", "Алма ТВ", "АлмаТВ", "Otau TV",
        "Отау ТВ", "Transtelecom", "Транстелеком", "Beeline Home", "Билайн Домашний", "2Day Telecom", "Ту Дэй Телеком",
        "Алсеко", "Alseco", "Астана ЕРЦ", "Astana ERC", "Алматы Су", "Almaty Su", "Астана Су Арнасы",
        "Astana Su Arnasy", "Шымкент Су", "Алматыэнергосбыт", "Almatyenergosbyt", "Астанаэнергосбыт",
        "Astanaenergosbyt", "Алматинские тепловые сети", "АлТС", "Астана Теплотранзит", "Казтрансгаз Аймак",
        "Kaztransgas Aimak", "QazaqGaz Аймақ", "Горгаз", "Энергосбыт",
    ),
    "food": (
        "Magnum", "Магнум", "Small", "Смолл", "Смол", "Galmart", "Галмарт", "Ramstore", "Рамстор", "Anvar", "Анвар",
        "Arzan", "Арзан", "Toimart", "Тоймарт", "Metro Cash and Carry", "Метро Кэш энд Керри", "Interfood",
        "Интерфуд", "Fresh Market", "Фреш Маркет",
    ),
    "cafe": (
        "Coffee Boom", "Кофе Бум", "Starbucks", "Старбакс", "Mokko", "Мокко", "Bahandi", "Баханди", "Salam Bro",
        "Салам Бро", "KFC", "КФС", "Burger King", "Бургер Кинг", "Dodo Pizza", "Додо Пицца", "Del Papa",
        "Дель Папа", "Hardee's", "Хардис", "Marrone Rosso", "Марроне Россо", "Rumi", "Руми", "Navat", "Нават",
        "Gakku", "Гакку",
    ),
    "health": (
        "Europharma", "Еврофарма", "Садыхан", "Sadykhan", "Биосфера", "Biosfera", "Гиппократ", "Gippokrat",
        "Invitro", "Инвитро", "Олимп", "Olymp", "КДЛ Олимп", "Аптека плюс", "Apteka plus",
    ),
    "transport": (
        "Onay", "Онай", "Avtobys", "Автобыс", "Helios", "Гелиос", "Qazaq Oil", "Казак Ойл", "Sinooil", "Синоил",
        "КазМунайГаз", "KazMunayGas", "Газпромнефть", "Gazprom Neft", "Royal Petrol", "Роял Петрол", "inDrive",
        "Indriver", "Индрайвер", "Қазақстан темір жолы", "Казахстан темир жолы", "Temir Zholy", "Темир Жолы",
        "Tulpar", "Тулпар",
    ),
    "leisure": (
        "Kinopark", "Кинопарк", "Chaplin", "Чаплин", "Ticketon", "Тикетон", "Kino.kz", "Кино кз", "Aviata",
        "Авиата", "Air Astana", "Эйр Астана", "FlyArystan", "Флай Арыстан", "SCAT", "Скат",
    ),
    "shopping": (
        "Sulpak", "Сулпак", "Mechta", "Мечта", "Technodom", "Технодом", "Lamoda", "Ламода", "Flip.kz", "Флип",
        "Marwin", "Марвин", "Meloman", "Меломан", "Белый Ветер", "Beliy Veter",
    ),
}

SUBSCRIPTION_HINTS = ("yandex plus", "netflix", "spotify", "youtube premium", "apple", "ivi", "kinopoisk", "openai",
                      "chatgpt", "anthropic", "claude", "telegram premium", "google")

PRESETS: list[dict] = [
    # The three shocks the macro data are used for (they are not in the forecast itself: on real statements neither
    # inflation nor the rate improved it, evaluation/results/2026-12-23-macro-gain-real.md). `shocks` is what
    # /scenarios/run takes: fx = % the dollar rises against the tenge (the tenge loses 1 − 1/1.2 ≈ 17% of its value at +20);
    # inflation = target annual inflation, %: a preset with `over_cpi_pp` is today's official figure plus that many points,
    # filled in by scenario_store.presets; jobloss = months with no income.
    {"id": "fx20", "name": "Доллар +20% к тенге", "description": "Курс доллара вырастает на 20%: дорожают платежи и траты в долларах и "
     "часть импортных товаров, деньги и доход в долларах стоят больше тенге",
     "shocks": [{"type": "fx", "value": 20}]},
    {"id": "inf5", "name": "Инфляция +5 п.п.", "description": "Цены в тенге растут быстрее на 5 процентных пунктов в год: дорожают "
     "повседневные траты; платежи по кредитам и рассрочкам не меняются",
     "shocks": [{"type": "inflation", "value": 0}], "over_cpi_pp": 5},
    {"id": "inc20", "name": "Доход −20%", "description": "Сокращение премии или часов",
     "shocks": [{"type": "income", "value": 20}]},
    {"id": "job3", "name": "Три месяца без дохода", "description": "Доход 0 на время поиска, расходы остаются",
     "shocks": [{"type": "jobloss", "value": 3}]},
]
