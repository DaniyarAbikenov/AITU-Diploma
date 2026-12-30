"""The support chat in kk and en: the bot's lines, the buttons and the ready answers (services/support.py)."""

# Russian text -> (kk, en); merged into the catalogue of core/messages_errors.py
LINES: dict[str, tuple[str, str]] = {
    "Здравствуйте, опишите, что случилось.": ("Сәлеметсіз бе, не болғанын сипаттаңыз.", "Hello, please describe what happened."),
    "Не похоже на адрес. Напишите email так: name@example.com": ("Мекенжайға ұқсамайды. Email-ді былай жазыңыз: name@example.com", "That does not look like an address. Write the email like this: name@example.com"),
    "Помогло": ("Көмектесті", "It helped"),
    "Рады, что получилось. Если появится что-то ещё, пишите.": ("Нәтиже болғанына қуаныштымыз. Тағы бірдеңе туындаса, жазыңыз.", "Glad it worked. If anything else comes up, write to us."),
    "Не помогло, продолжу писать": ("Көмектеспеді, жазуды жалғастырамын", "It did not help, I will keep writing"),
    "Расскажите, что именно не получилось.": ("Нақты не болмағанын айтып беріңіз.", "Tell us what exactly did not work."),
    "Это всё": ("Бәрі осы", "That is all"),
    "Другое": ("Басқасы", "Other"),
    "Опишите подробнее, что случилось.": ("Не болғанын толығырақ сипаттаңыз.", "Describe in more detail what happened."),
    "Спасибо. Напишите ваш email, и мы ответим вам, как только разберёмся.": ("Рахмет. Email-іңізді жазыңыз, түсінісімен жауап береміз.", "Thank you. Write your email and we will answer as soon as we sort it out."),
    "Добавили к вашему обращению. Ответим на email, который вы оставили.": ("Өтінішіңізге қостық. Қалдырған email-іңізге жауап береміз.", "Added to your request. We will answer to the email you left."),
    "Возможно, вам подойдёт один из этих ответов. Выберите его или продолжайте писать.": ("Мүмкін, мына жауаптардың бірі сәйкес келер. Оны таңдаңыз немесе жазуды жалғастырыңыз.", "One of these answers may fit. Choose it or keep writing."),
    "Записали. Расскажите, что ещё важно, или напишите «это всё».": ("Жазып алдық. Тағы не маңызды екенін айтыңыз немесе «бәрі осы» деп жазыңыз.", "Noted. Tell us what else matters, or write “that is all”."),
    "В этом разговоре слишком много сообщений. Оставьте email, и мы ответим.": ("Бұл әңгімеде хабар тым көп. Email қалдырыңыз, біз жауап береміз.", "There are too many messages in this conversation. Leave your email and we will answer."),
    "Напишите сообщение": ("Хабар жазыңыз", "Write a message"),
    "Разговор не найден": ("Әңгіме табылмады", "Conversation not found"),
    "Такого вопроса нет": ("Мұндай сұрақ жоқ", "There is no such question"),
    "У обращения нет email: ответить некуда": ("Өтініште email жоқ: жауап жіберетін жер жоқ", "The request has no email: there is nowhere to answer"),
}

PATTERNS: list[tuple[str, str, str]] = [
    (r"Готово, обращение отправлено\. Ответ придёт на (.+)\.", "Дайын, өтініш жіберілді. Жауап {1} мекенжайына келеді.", "Done, the request is sent. The answer will come to {1}."),
]

# key -> (button, answer, extra words that bring the question up)
FAQ: dict[str, dict[str, tuple[str, str, tuple[str, ...]]]] = {
    "kk": {
        "upload": ("Үзіндіні қалай жүктеуге болады", "«Операциялар» бөлімін ашып, «Үзіндіні жүктеу» түймесін басыңыз. Банк қосымшасынан PDF керек, 10 МБ-қа дейін. Кезең ұзақ болса, үзіндіні бөліп, мысалы айлап жүктеңіз. Қайта жүктеу операцияларды екі еселемейді.", ("жүктеу", "үзінді", "импорт", "файл")),
        "missing_ops": ("Жүктегеннен кейін операциялар жоғалды", "Кейбір жолдар бұрын жүктелген операциялардың қайталануы ретінде сүзілген болуы мүмкін. Үзінді жүктелгеннен кейін неше жол өткізілгенін және неге екенін көрсетеміз. Қате файлды немесе қате шотқа жүктесеңіз, жүктеулер тізімін ашып, соны болдырмаңыз.", ("жоғалды", "операция жоқ", "жартысы", "көрінбейді")),
        "balance": ("Қалдық сәйкес келмейді", "Қалдық үзінділер мен қолмен енгізілген операциялар бойынша есептеледі. Барлық шот жүктелгенін және үзінділер кезеңі үзіліссіз екенін тексеріңіз: үзінділер арасындағы үзіліс қалдықты ығыстырады. Шоттың бастапқы қалдығын қолмен түзетуге болады.", ("қалдық", "баланс", "сәйкес емес", "сома")),
        "bank": ("Менің банкім тізімде жоқ", "Қазір Kaspi Gold және депозит, Kaspi Pay, Halyk, Freedom, ForteBank, Еуразиялық банк және ЦентрКредит банкінің депозиттерінің үзінділері оқылады. Қалған операцияларды қолмен қосуға болады. Қай банк керек екенін жазыңыз, біз жазып қоямыз.", ("банк", "басқа банк", "қолдамайды")),
        "forecast": ("90 күндік болжам қалай жұмыс істейді", "Болжам төлемдеріңізді, табыстарыңызды және үзінділер бойынша әдеттегі шығындарыңызды алып, қалдықты алға қарай күн сайын есептейді. Үзінділердегі тарих неғұрлым ұзақ болса, ол өміріңізді соғұрлым дәл қайталайды. Ақша жетпеу мүмкіндігі үшін кемінде 90 күн тарих қажет.", ("болжам", "90 күн", "мүмкіндік", "ықтималдық")),
        "limit": ("«Күніне жұмсауға болады» саны қайдан", "Бұл ең жақын жетіспеушілікке немесе кезеңнің соңына дейінгі күндерге бөлінген бос ақша. Одан төлемдер мен күнделікті қажеттіліктер олар түсетін күні шегеріледі. Санның астында есебі бар «Бұл сан қайдан» түймесі бар.", ("күніне", "лимит", "жұмсауға болады", "бос ақша")),
        "delete": ("Деректерімді қалай жоюға болады", "Профиль, деректер бөлімі: тек деректерді немесе аккаунтты түгелдей жоюға болады. Болмаса, бізге жазыңыз.", ("жою", "өшіру", "аккаунт")),
        "login": ("Кіре алмаймын", "Email мен пернетақта қалпын тексеріңіз. Құпиясөзді ұмытсаңыз, кіру бетіндегі «Құпиясөзді ұмыттыңыз ба?» сілтемесін басыңыз: жаңасына сілтеме жібереміз. Көмектеспесе, тіркелген email-іңізді бізге жазыңыз.", ("кіру", "құпиясөз", "бұғатталған", "логин")),
    },
    "en": {
        "upload": ("How to upload a statement", "Open “Operations” and press “Upload a statement”. You need a PDF from the bank's app, up to 10 MB. If the period is long, upload the statement in parts, for example by month. Uploading again does not double the operations.", ("upload", "statement", "pdf", "import", "file")),
        "missing_ops": ("Operations disappeared after the upload", "Some rows may have been filtered out as repeats of operations that were already uploaded. After a statement is uploaded we show how many rows were skipped and why. If you uploaded the wrong file or to the wrong account, open the list of uploads and cancel that one.", ("disappeared", "missing", "no operations", "half")),
        "balance": ("The balance does not match", "The balance is calculated from statements and manually entered operations. Check that all accounts are uploaded and the statement period has no gaps: a gap between statements shifts the balance. The starting balance of an account can be corrected by hand.", ("balance", "does not match", "mismatch", "amount")),
        "bank": ("My bank is not in the list", "Right now statements of Kaspi Gold and the deposit, Kaspi Pay, Halyk, Freedom, ForteBank, Eurasian Bank and CenterCredit Bank deposits are read. Other operations can be added by hand. Write which bank you need and we will note it down.", ("bank", "other bank", "not supported")),
        "forecast": ("How the 90-day forecast works", "The forecast takes your payments, income and usual spending from statements and calculates the balance forward day by day. The longer the history in statements, the closer it follows your life. The chance of a shortfall needs at least 90 days of history.", ("forecast", "90 day", "chance", "probability")),
        "limit": ("Where the “can spend per day” number comes from", "It is free money divided by the days until the nearest shortfall or the end of the period. Payments and daily needs are subtracted from it on the day they fall. Under the number there is a “Where this number comes from” button with the calculation.", ("per day", "limit", "can spend", "free money")),
        "delete": ("How to delete my data", "Profile, the data section: you can delete only the data or the whole account. If it does not work, write to us.", ("delete", "deletion", "erase", "account")),
        "login": ("I cannot sign in", "Check the email and the keyboard layout. If you forgot the password, press “Forgot the password?” on the sign-in page and we will send a link for a new one. If that does not help, write to us with the email you registered with.", ("sign in", "log in", "login", "password", "blocked")),
    },
}

DONE_WORDS = {"that is all", "that's all", "thats all", "done", "nothing else", "that is it", "бәрі осы", "бәрі", "болды", "басқа ештеңе жоқ"}
