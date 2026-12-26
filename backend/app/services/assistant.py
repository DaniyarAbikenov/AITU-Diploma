"""The assistant's chips: the code counts and words the answer; a model may only retell it. The model's text is taken only
when every number in it stands in the answer the code wrote; otherwise that answer is shown as is.

The model comes from services/llm (a local Ollama by default; an external provider only when the environment names one:
then one finished sentence with numbers leaves the server, never a statement). The admin turns it off with the variable
`assistant.llm`."""
import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import lang
from app.core.config import settings
from app.models import SystemVariable
from app.services import llm, sysvars

log = logging.getLogger(__name__)

SWITCH = "assistant.llm"
MAX_ANSWER = 600
PROMPT = ("Ты помощник в приложении о личных деньгах. Перескажи ответ простыми словами по-русски, два-три коротких "
          "предложения. Не меняй и не добавляй чисел и дат, не давай советов об инвестициях. Напиши только ответ.")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября",
          "декабря")


def money(value: float) -> str:
    return f"{round(value):,}".replace(",", " ") + " ₸"


MONTHS_KK = ("қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз", "қыркүйек", "қазан", "қараша", "желтоқсан")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def day(value) -> str:
    """«26 декабря», «26 желтоқсан», «December 26»: in the language of the request or the chat (core/lang.py)."""
    code = lang.current()
    if code == "en":
        return f"{MONTHS_EN[value.month - 1]} {value.day}"
    return f"{value.day} {(MONTHS_KK if code == 'kk' else MONTHS)[value.month - 1]}"


def enabled(db: Session) -> bool:
    return llm.configured() is not None and bool(sysvars.get(db, SWITCH, 1))


def ensure_variables(db: Session) -> None:
    if db.scalar(select(SystemVariable).where(SystemVariable.key == SWITCH)) is None:
        sysvars.put(db, SWITCH, 1, None, category="other", title_ru="Ассистент: ответы пересказывает локальная модель",
                    note="1 — да, 0 — только шаблонные ответы")
    db.commit()


def _numbers(text: str) -> set[str]:
    """The numbers of a text, however the thousands are spaced or the decimals written."""
    joined = re.sub(r"(?<=\d)[\s  ](?=\d{3}\b)", "", text)
    return {n.replace(",", ".").removesuffix(".0") for n in re.findall(r"\d+(?:[.,]\d+)?", joined)}


def faithful(answer: str, template: str) -> bool:
    return 0 < len(answer) <= MAX_ANSWER and _numbers(answer) <= _numbers(template)


def _ask_model(question: str, template: str) -> str:
    provider = llm.configured()
    if provider is None:
        raise llm.LLMError("no provider")
    got = provider.complete(PROMPT, f"Вопрос: {question}\nОтвет с цифрами: {template}",
                            llm.Limits(settings.llm_max_tokens, settings.llm_timeout))
    log.info("llm %s: %d in, %d out tokens", provider.name, got.input_tokens, got.output_tokens)
    return got.text


def retell(db: Session, question: str, template: str) -> tuple[str, str]:
    """(the answer, "model" or "template")."""
    if enabled(db):
        try:
            answer = _ask_model(question, template)
            if faithful(answer, template):
                return answer, "model"
        except llm.LLMError:
            log.warning("the model did not answer: the template is shown")
    return template, "template"
