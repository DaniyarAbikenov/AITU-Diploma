"""Letters. One entry per template, one text per language (ru, en, kk). Values are escaped for the HTML part; a link is
checked by the caller (`mail.safe_link`). Adding a letter: a new key here, nothing else."""
from html import escape

LANGS = ("ru", "en", "kk")

# {name} {link} {hours} {app} {text}: the only places where a value is put in
TEMPLATES: dict[str, dict[str, dict[str, str]]] = {
    "test": {
        "ru": {"subject": "Проверка почты", "body": "Это проверочное письмо из «{app}». Если вы его получили, отправка почты настроена верно."},
        "en": {"subject": "Mail check", "body": "This is a test letter from {app}. If you received it, sending mail is set up correctly."},
        "kk": {"subject": "Пошта тексеруі", "body": "Бұл {app} жүйесінен жіберілген тексеру хаты. Егер сіз оны алсаңыз, пошта дұрыс бапталған."},
    },
    "welcome": {
        "ru": {"subject": "Добро пожаловать", "body": "Здравствуйте, {name}!\n\nВы зарегистрировались в «{app}». Начните с загрузки выписки или добавьте доходы и платежи вручную."},
        "en": {"subject": "Welcome", "body": "Hello, {name}!\n\nYou signed up for {app}. Start by uploading a statement or add your income and payments by hand."},
        "kk": {"subject": "Қош келдіңіз", "body": "Сәлем, {name}!\n\nСіз {app} жүйесінде тіркелдіңіз. Үзіндіні жүктеңіз немесе кіріс пен төлемдерді қолмен қосыңыз."},
    },
    "password_changed": {
        "ru": {"subject": "Пароль изменён", "body": "Здравствуйте, {name}!\n\nПароль вашей учётной записи в «{app}» изменён. Остальные входы отключены: Telegram, вход по Face ID, Google с другой почтой и токены ИИ-клиентов. Подключить их снова можно в профиле. Если это были не вы, срочно напишите в поддержку."},
        "en": {"subject": "Password changed", "body": "Hello, {name}!\n\nThe password of your {app} account was changed. The other ways to sign in are off: Telegram, Face ID, Google with another email and AI client tokens. You can connect them again in your profile. If it was not you, contact support right away."},
        "kk": {"subject": "Құпиясөз өзгертілді", "body": "Сәлем, {name}!\n\n{app} тіркелгісінің құпиясөзі өзгертілді. Басқа кіру жолдары өшірілді: Telegram, Face ID, басқа поштадағы Google және ЖИ-клиент токендері. Оларды профильде қайта қосуға болады. Егер мұны сіз жасамасаңыз, дереу қолдау қызметіне жазыңыз."},
    },
    "support_reply": {
        "ru": {"subject": "Ответ службы поддержки", "body": "Здравствуйте!\n\n{text}\n\nЕсли остались вопросы, напишите в чат поддержки в «{app}».\n\n{name}, поддержка"},
        "en": {"subject": "Support reply", "body": "Hello!\n\n{text}\n\nIf you have more questions, write to the support chat in {app}.\n\n{name}, support"},
        "kk": {"subject": "Қолдау қызметінің жауабы", "body": "Сәлем!\n\n{text}\n\nСұрақтар болса, {app} ішіндегі қолдау чатына жазыңыз.\n\n{name}, қолдау қызметі"},
    },
    "support_new": {
        "ru": {"subject": "Новое обращение в поддержку", "body": "Здравствуйте, {name}!\n\nНовое обращение: {text}\n\nОтветить можно в админке: {link}"},
        "en": {"subject": "New support request", "body": "Hello, {name}!\n\nNew request: {text}\n\nReply in the admin: {link}"},
        "kk": {"subject": "Қолдауға жаңа өтініш", "body": "Сәлем, {name}!\n\nЖаңа өтініш: {text}\n\nЖауап беру: {link}"},
    },
    "confirm_email": {
        "ru": {"subject": "Подтвердите почту", "body": "Здравствуйте, {name}!\n\nЧтобы подтвердить почту, откройте ссылку:\n{link}\n\nСсылка действует {hours} ч. Если вы не регистрировались, просто проигнорируйте письмо."},
        "en": {"subject": "Confirm your e-mail", "body": "Hello, {name}!\n\nTo confirm your e-mail, open the link:\n{link}\n\nThe link is valid for {hours} h. If you did not sign up, just ignore this letter."},
        "kk": {"subject": "Поштаны растаңыз", "body": "Сәлем, {name}!\n\nПоштаны растау үшін сілтемені ашыңыз:\n{link}\n\nСілтеме {hours} сағат жарамды. Егер сіз тіркелмеген болсаңыз, бұл хатқа мән бермеңіз."},
    },
}
TEMPLATES["password_reset"] = {
    "ru": {"subject": "Сброс пароля", "body": "Здравствуйте, {name}!\n\nЧтобы задать новый пароль, откройте ссылку:\n{link}\n\nСсылка действует {hours} ч и работает один раз. Если вы не просили сброс, проигнорируйте письмо: пароль останется прежним."},
    "en": {"subject": "Password reset", "body": "Hello, {name}!\n\nTo set a new password, open the link:\n{link}\n\nThe link is valid for {hours} h and works once. If you did not ask for a reset, ignore this letter: your password stays as it is."},
    "kk": {"subject": "Құпиясөзді қалпына келтіру", "body": "Сәлем, {name}!\n\nЖаңа құпиясөз орнату үшін сілтемені ашыңыз:\n{link}\n\nСілтеме {hours} сағат жарамды және бір рет қана жұмыс істейді. Егер сіз сұрамаған болсаңыз, хатқа мән бермеңіз: құпиясөз өзгермейді."},
}
TEMPLATES["login_code"] = {
    "ru": {"subject": "Код подтверждения", "body": "Здравствуйте!\n\nКод подтверждения почты в «{app}»: {code}\n\nОн действует 10 минут. Если вы его не просили, проигнорируйте письмо и никому не называйте код."},
    "en": {"subject": "Confirmation code", "body": "Hello!\n\nYour {app} e-mail confirmation code: {code}\n\nIt is valid for 10 minutes. If you did not ask for it, ignore this letter and never share the code."},
    "kk": {"subject": "Растау коды", "body": "Сәлем!\n\n{app} жүйесіндегі поштаны растау коды: {code}\n\nКод 10 минут жарамды. Егер сіз сұрамаған болсаңыз, хатқа мән бермеңіз және кодты ешкімге айтпаңыз."},
}
DEFAULTS = {"name": "", "link": "", "hours": "24", "code": "", "app": "Baiyz", "text": ""}


class Missing(ValueError):
    pass


def render(template: str, lang: str, params: dict | None) -> tuple[str, str, str]:
    """(subject, plain text, html). An unknown language falls back to Russian; an unknown template is an error."""
    if template not in TEMPLATES:
        raise Missing(f"нет шаблона {template}")
    texts = TEMPLATES[template].get(lang) or TEMPLATES[template]["ru"]
    values = {**DEFAULTS, **{k: str(v) for k, v in (params or {}).items() if k in DEFAULTS}}
    body = texts["body"].format(**values)
    paragraphs = "".join(f"<p>{escape(p).replace(chr(10), '<br>')}</p>" for p in body.split("\n\n"))
    return texts["subject"].format(**values), body, f"<!doctype html><html><body style=\"font-family:sans-serif\">{paragraphs}</body></html>"
