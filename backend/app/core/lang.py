"""The language of the answer: ru (default and the source of every text), kk, en.

Where it comes from, in this order: the `X-Language` header the site sends with every request, then `Accept-Language`,
then Russian. A person's own choice is kept in users.language (the bot and the morning summary read it: nobody is
on the site then). Every text has a Russian original; a translation that does not exist yet is shown in Russian,
never as an empty string or a key. Texts that the code builds are picked with `pick(ru, kk, en)`; texts that are
fixed sentences go through the catalogue in `core/messages.py`; JSON catalogues (limit messages, insights) keep
translations beside the original (`<name>.kk.json`, `<name>.en.json`, see `overlay`)."""
from contextvars import ContextVar

LANGS = ("ru", "kk", "en")
DEFAULT = "ru"
_current: ContextVar[str] = ContextVar("lang", default=DEFAULT)


def normalize(code: str | None) -> str | None:
    """"kk-KZ", "KZ", "en_US" -> "kk", "kk", "en"; anything else -> None."""
    c = (code or "").strip().lower().replace("_", "-").split("-")[0]
    if c == "kz":
        return "kk"
    return c if c in LANGS else None


def of_header(value: str | None) -> str | None:
    """The best of an Accept-Language value that we speak: "kk;q=0.8, en;q=0.9" -> "en"."""
    best, best_q = None, -1.0
    for part in (value or "").split(","):
        tag, _, q = part.strip().partition(";q=")
        lang = normalize(tag)
        try:
            weight = float(q) if q else 1.0
        except ValueError:
            weight = 0.0
        if lang and weight > best_q:
            best, best_q = lang, weight
    return best


def of_scope(scope: dict) -> str:
    headers = {k.lower(): v for k, v in scope.get("headers", [])}
    explicit = normalize(headers.get(b"x-language", b"").decode("latin-1"))
    return explicit or of_header(headers.get(b"accept-language", b"").decode("latin-1")) or DEFAULT


def current() -> str:
    return _current.get()


def use(lang: str | None):
    """Sets the language for the code that follows (a request, a bot update, a scheduled message). Returns a token for `reset`."""
    return _current.set(normalize(lang) or DEFAULT)


def reset(token) -> None:
    _current.reset(token)


def pick(ru: str, kk: str | None = None, en: str | None = None, lang: str | None = None) -> str:
    code = lang or current()
    return (kk if code == "kk" else en if code == "en" else ru) or ru


def plural(n: int, ru_forms: tuple[str, str, str], kk: str, en_forms: tuple[str, str], lang: str | None = None) -> str:
    """The noun after a number: Russian has three forms, Kazakh one (a noun after a number stays singular), English two."""
    code = lang or current()
    if code == "kk":
        return kk
    if code == "en":
        return en_forms[0] if abs(n) == 1 else en_forms[1]
    a = abs(n) % 100
    b = a % 10
    return ru_forms[2] if 10 < a < 20 else ru_forms[1] if 1 < b < 5 else ru_forms[0] if b == 1 else ru_forms[2]


def overlay(base, over):
    """The original with translated values on top, key by key; what is not translated stays as it was."""
    if isinstance(base, dict) and isinstance(over, dict):
        return {k: overlay(v, over[k]) if k in over else v for k, v in base.items()}
    if isinstance(base, list) and isinstance(over, list) and len(base) == len(over):
        return [overlay(b, o) for b, o in zip(base, over, strict=True)]
    return base if over is None else over
