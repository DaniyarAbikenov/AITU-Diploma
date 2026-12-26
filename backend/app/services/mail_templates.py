"""Letters. One entry per template, one text per language (ru, en, kk). Values are escaped for the HTML part; a link is
checked by the caller (`mail.safe_link`). Adding a letter: a new key here, nothing else."""
from html import escape

LANGS = ("ru", "en", "kk")

# {name} {link} {hours} {app}: the only places where a value is put in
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
        "ru": {"subject": "Пароль изменён", "body": "Здравствуйте, {name}!\n\nПароль вашей учётной записи в «{app}» изменён. Если это были не вы, срочно напишите в поддержку."},
        "en": {"subject": "Password changed", "body": "Hello, {name}!\n\nThe password of your {app} account was changed. If it was not you, contact support right away."},
        "kk": {"subject": "Құпиясөз өзгертілді", "body": "Сәлем, {name}!\n\n{app} тіркелгісінің құпиясөзі өзгертілді. Егер мұны сіз жасамасаңыз, дереу қолдау қызметіне жазыңыз."},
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
DEFAULTS = {"name": "", "link": "", "hours": "24", "app": "Financial Life Navigator"}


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
