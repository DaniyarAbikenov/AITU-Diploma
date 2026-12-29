"""Hiding what identifies a person in the text of an operation, before the rows are stored (and, in the browser,
before they are sent). Pure standard library: the same file runs on the server and in the browser (Pyodide), and
the same text always gives the same result, so a statement loaded twice, in either way, is still recognised.

This is masking, not anonymity. It removes the identity numbers and shortens a person's name to initials. The sums,
the dates and the shops stay, and together they can still point at a person. A name is not hashed: a hash of a short
name is found with a dictionary, initials only narrow the candidates down.

What changes:
  - 12 digits in a row (an ИИН or БИН)               -> «ИИН ***»
  - a Kazakh IBAN                                      -> «KZ…1234» (the last four digits stay: the account is found by them)
  - a card number of 13-19 digits                      -> «…1234»
  - a phone number                                     -> «+7 *** ***-**-»  and the last two digits
  - the name of a person after «Перевод» / «Пополнение» -> initials («Иванов Иван» -> «И. И.»)
  - a name after «от», «для», «Плательщик», «Получатель», «Отправитель», «Вкладчик», «Входящий перевод» anywhere in
    the text                                           -> initials («от Иванов Иван Иванович» -> «от И. И. И.»)
Organisations, shops and bank words are never touched: the categories and the shared merchant hints work on them."""
import re
from dataclasses import replace

IIN_RE = re.compile(r"(?<![\d*])\d{12}(?![\d*])")
IBAN_RE = re.compile(r"\bKZ\d{2}[0-9A-Z]{9,}?(\d{4})\b")
CARD_RE = re.compile(r"(?<![\d*])(?:\d[ -]?){12,18}(\d{4})(?![\d*])")
PHONE_RE = re.compile(r"(?<![\d*])(?:\+7|8|7)[\s(-]*(\d{3})[\s)-]*\d{3}[\s-]*\d{2}[\s-]*(\d{2})(?!\d)")
# «Перевод: Иванов Иван», «Пополнение: ДРУГОВ ДРУГ», «Перевод на карту Иван И.», «Перевод от Иван И.»
PREFIX_RE = re.compile(r"^(?P<head>(?:Перевод|Пополнение|Вознаграждение)(?:\s+(?:на\s+карту|с\s+карты|от|на|для))?:?\s+)(?P<rest>.+)$",
                       re.IGNORECASE | re.DOTALL)
WORD = r"(?:[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі'’-]+|[А-ЯЁӘҒҚҢӨҰҮҺІ]{2,}|[A-Z][a-z'’-]+|[A-Z]{2,}|[А-ЯЁӘҒҚҢӨҰҮҺІA-Z]\.(?:[А-ЯЁӘҒҚҢӨҰҮҺІA-Z]\.)?)"
NAME_RE = re.compile(rf"^{WORD}(?:\s+{WORD}){{1,2}}$")
# A name in the middle of the text: «Поступление перевода от Иванов Иван Иванович», «Плательщик: Иванов И.». The words that
# introduce a person; the name is two or three words, the third one never a Latin capitals word («COMTYPE»).
INLINE_WORD = r"(?:[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі'’-]+|[А-ЯЁӘҒҚҢӨҰҮҺІ]{2,}|[A-Z][a-z'’-]+|[А-ЯЁӘҒҚҢӨҰҮҺІA-Z]\.(?:[А-ЯЁӘҒҚҢӨҰҮҺІA-Z]\.)?)"
INLINE_RE = re.compile(
    r"(?P<head>(?<![\wА-Яа-яЁё])(?i:от|для|плательщик|получатель|отправитель|вкладчик|владелец|клиент|"
    r"(?:входящий|исходящий)\s+перевод)\s*:?\s+)"
    rf"(?P<name>{INLINE_WORD}(?:\s+{INLINE_WORD}){{1,2}})(?![\w])")
# words that make the text a company or a bank and not a person
ORGANISATION = frozenset(
    "ТОО АО ИП ООО ОАО ЗАО LLP LLC TOO KASPI HALYK FORTE FREEDOM BANK БАНК ЦЕНТРКРЕДИТ ЕВРАЗИЙСКИЙ ОТБАСЫ "
    "ДЕПОЗИТ КАРТА СЧЕТ СЧЁТ КАРТУ ГОЛД GOLD PAY БАНКА НАРОДНЫЙ НАРОДНОГО КАЗАХСТАН".split())


def _initial(word: str) -> str:
    if word.endswith(".") and len(word.replace(".", "")) <= 2 and word.replace(".", "").isupper():
        return word  # already initials: «Р.» or «Р.Р.»
    return word[0].upper() + "."


def _is_name(text: str) -> bool:
    if not NAME_RE.match(text):
        return False
    return not any(w.strip(".").upper() in ORGANISATION for w in text.split())


def _inline_name(m: re.Match) -> str:
    name = m.group("name")
    if not _is_name(name):
        return m.group(0)
    return m.group("head") + " ".join(_initial(w) for w in name.split())


def mask_merchant(text: str) -> str:
    """The text of one operation with identity numbers hidden and a person's name cut to initials. Idempotent."""
    if not text:
        return text
    out = IBAN_RE.sub(lambda m: "KZ…" + m.group(1), text)
    out = PHONE_RE.sub(lambda m: f"+7 {'*' * 3} ***-**-{m.group(2)}", out)
    out = IIN_RE.sub("ИИН ***", out)
    out = CARD_RE.sub(lambda m: "…" + m.group(1), out)
    out = INLINE_RE.sub(_inline_name, out)
    m = PREFIX_RE.match(out)
    if m and _is_name(m.group("rest").strip()):
        out = m.group("head") + " ".join(_initial(w) for w in m.group("rest").split())
    return out


def mask_statement(parsed):
    """A copy of a ParsedStatement whose rows are masked. The sums, dates, marks and categories stay as they were."""
    rows = [replace(r, merchant=mask_merchant(r.merchant)) for r in parsed.rows]
    return replace(parsed, rows=rows)
