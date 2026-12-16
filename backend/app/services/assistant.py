"""The assistant's chips: the code counts and words the answer; a small local model may only retell it. No API of a
model provider is ever called (the data does not leave the server). The model's text is taken only when every number in
it stands in the answer the code wrote; otherwise that answer is shown as is.

The model runs in Ollama (OLLAMA_URL, OLLAMA_MODEL); the admin turns it off with the variable `assistant.llm`."""
import logging
import re

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import SystemVariable
from app.services import sysvars

log = logging.getLogger(__name__)

SWITCH = "assistant.llm"
MAX_ANSWER = 600
PROMPT = ("Ты помощник в приложении о личных деньгах. Перескажи ответ простыми словами по-русски, два-три коротких "
          "предложения. Не меняй и не добавляй чисел и дат, не давай советов об инвестициях. Напиши только ответ.")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября",
          "декабря")


def money(value: float) -> str:
    return f"{round(value):,}".replace(",", " ") + " ₸"


def day(value) -> str:
    return f"{value.day} {MONTHS[value.month - 1]}"


def enabled(db: Session) -> bool:
    return bool(settings.ollama_url) and bool(sysvars.get(db, SWITCH, 1))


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
    r = httpx.post(f"{settings.ollama_url.rstrip('/')}/api/chat", timeout=httpx.Timeout(20, connect=1), json={
        "model": settings.ollama_model, "stream": False, "think": False, "options": {"temperature": 0.2},
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": f"Вопрос: {question}\nОтвет с цифрами: {template}"}]})
    r.raise_for_status()
    return str(r.json()["message"]["content"]).strip()


def retell(db: Session, question: str, template: str) -> tuple[str, str]:
    """(the answer, "model" or "template")."""
    if enabled(db):
        try:
            answer = _ask_model(question, template)
            if faithful(answer, template):
                return answer, "model"
        except (httpx.HTTPError, KeyError, ValueError):
            log.warning("the local model did not answer: the template is shown")
    return template, "template"
