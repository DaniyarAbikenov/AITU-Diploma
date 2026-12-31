"""Search over the general knowledge of the app, for the chat (ADR-0013): the definitions of «Откуда это число» and the
entries of the knowledge base of hints. Nothing personal is indexed: the texts are the same for everyone, so a hit
needs no access check and can be quoted with its source.

Plain BM25 over words cut to their first five letters (a light stem for Russian endings). No embeddings and no
service: it works offline and a test can pin what a question finds."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from app.core import lang
from app.explain.registry import DEFS
from app.insights import kb

K1, B = 1.5, 0.75
STEM = 5
TOP = 3
SNIPPET = 500
STOP = {"и", "в", "на", "не", "что", "как", "это", "я", "мне", "у", "с", "по", "из", "для", "или", "а", "ли", "мой", "моя",
        "мои", "то", "за", "от", "до", "при", "же", "бы", "так", "где", "когда", "какой", "какая", "какие", "сколько",
        # English and Kazakh question words: the index is built per language, a question comes in any of them
        "how", "is", "are", "the", "a", "an", "my", "of", "to", "in", "out", "do", "does", "i", "me", "can", "what", "it",
        "қалай", "қандай", "мен", "және", "үшін", "бұл"}


@dataclass(frozen=True)
class Doc:
    id: str
    source: str  # where a person can read it
    title: str
    text: str
    terms: str = ""  # how people ask for it, in the three languages; indexed, never shown


# How a person asks for each number of the registry, in ru / kk / en. The registry texts are Russian only, so without
# this a question in another language, or one that says «лимит на день» for «Можно тратить в день», finds nothing of it.
TERMS: dict[str, str] = {
    "forecast_macro": "инфляция курс доллара индексация влияние на прогноз; инфляция бағам доллар индекстеу болжам; "
                      "inflation exchange rate dollar indexation forecast",
    "safe_daily": "лимит на день дневной лимит дневной бюджет сколько можно тратить в день свободно на день; "
                  "күндік лимит күніне қанша жұмсауға болады күндік шектеу; "
                  "daily limit daily spending limit safe to spend per day how much can I spend a day",
    "savings_potential": "сколько можно сэкономить в месяц экономия сбережения; айына қанша үнемдеуге болады үнемдеу; "
                         "savings potential how much can I save a month",
    "account_balance": "остаток на счёте баланс счёта сколько денег на счету; шоттағы қалдық шот балансы; "
                       "account balance money on the account",
    "reserve_days": "запас в днях на сколько дней хватит денег; күнмен қор ақша неше күнге жетеді; "
                    "reserve in days how many days the money lasts runway",
    "goal_saved": "накоплено на цель сколько накоплено копилка; мақсатқа жиналған қаражат жинақ; "
                  "saved toward a goal savings progress piggy bank",
    "subcategory_breakdown": "что внутри категории подкатегории разбивка трат; санаттың ішінде не бар санат бойынша бөлу; "
                             "what is inside a category breakdown subcategories",
    "goal_required": "сколько откладывать в месяц на цель к сроку взнос; мақсатқа айына қанша жинау керек мерзім; "
                     "how much to save a month for a goal by the deadline monthly contribution",
    "cushion_months": "запас в месяцах финансовая подушка безопасности на сколько месяцев; айлармен қор қауіпсіздік жастығы; "
                      "cushion in months emergency fund how many months",
    "asset_net": "что получите за имущество продажа имущества чистая стоимость; мүлік үшін не аласыз мүлікті сату құны; "
                 "asset net value what you get for selling property",
    "spend_pace_max": "темп трат режим свободно тратить без ограничений; жұмсау қарқыны еркін режим; "
                      "spending pace free mode no limits",
    "spend_pace_normal": "темп трат режим нормальный обычный; жұмсау қарқыны қалыпты режим; spending pace normal mode",
    "spend_pace_save": "темп трат режим жёстко экономить; жұмсау қарқыны қатаң үнемдеу режимі; spending pace strict saving mode",
}

# A question about how a number is worked out belongs to the explanations before the tips on the same subject.
HOW = {"счита", "расчи", "посчи", "формул", "откуд", "есепт", "calcu", "compu", "formu", "worke"}
HOW_BOOST = 3.0


def words(text: str) -> list[str]:
    return [w[:STEM] for w in re.findall(r"[а-яёa-zәіңғүұқөһ0-9]+", text.lower()) if w not in STOP]


def corpus() -> list[Doc]:
    docs = [Doc(f"explain:{d.id}", "Откуда это число", d.title,
                " ".join((d.summary, d.formula, "Данные: " + ", ".join(d.sources), *d.how)), TERMS.get(d.id, "")) for d in DEFS]
    for e in kb.load(lang.current()).entries:
        message = (e.get("message") or {}).get("base_text", "")
        docs.append(Doc(f"kb:{e['id']}", "База знаний", e["title"],
                        " ".join(x for x in (e.get("topic"), e.get("interpretation_goal"), message) if x)))
    return docs


@lru_cache(maxsize=3)
def _index(code: str) -> tuple[list[Doc], list[Counter], dict[str, int], float]:
    """One index per language: the knowledge base of hints is translated, so a Kazakh question must not meet a Russian index."""
    token = lang.use(code)
    try:
        docs = corpus()
    finally:
        lang.reset(token)
    tf = [Counter(words(f"{d.title} {d.title} {d.terms} {d.text}")) for d in docs]  # the title counts twice
    df: Counter = Counter()
    for c in tf:
        df.update(c.keys())
    return docs, tf, dict(df), sum(sum(c.values()) for c in tf) / max(len(tf), 1)


def search(query: str, top: int = TOP) -> list[dict]:
    """The best documents for a question: {id, source, title, text}, best first; nothing when no word matches."""
    docs, tf, df, avg = _index(lang.current())
    q = set(words(query))
    how = bool(q & HOW)
    scored = []
    for d, c in zip(docs, tf, strict=True):
        length = sum(c.values())
        score = sum(math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5)) * c[w] * (K1 + 1)
                    / (c[w] + K1 * (1 - B + B * length / avg)) for w in q if w in c)
        if score > 0:
            scored.append((score * HOW_BOOST if how and d.id.startswith("explain:") else score, d))
    scored.sort(key=lambda x: -x[0])
    return [{"id": d.id, "source": d.source, "title": d.title, "text": d.text[:SNIPPET]} for _, d in scored[:top]]
