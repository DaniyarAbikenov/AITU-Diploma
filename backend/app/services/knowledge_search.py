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
        "мои", "то", "за", "от", "до", "при", "же", "бы", "так", "где", "когда", "какой", "какая", "какие", "сколько"}


@dataclass(frozen=True)
class Doc:
    id: str
    source: str  # where a person can read it
    title: str
    text: str


def words(text: str) -> list[str]:
    return [w[:STEM] for w in re.findall(r"[а-яёa-z0-9]+", text.lower()) if w not in STOP]


def corpus() -> list[Doc]:
    docs = [Doc(f"explain:{d.id}", "Откуда это число", d.title,
                " ".join((d.summary, d.formula, "Данные: " + ", ".join(d.sources), *d.how))) for d in DEFS]
    for e in kb.load(lang.current()).entries:
        message = (e.get("message") or {}).get("base_text", "")
        docs.append(Doc(f"kb:{e['id']}", "База знаний", e["title"],
                        " ".join(x for x in (e.get("topic"), e.get("interpretation_goal"), message) if x)))
    return docs


@lru_cache(maxsize=1)
def _index() -> tuple[list[Doc], list[Counter], dict[str, int], float]:
    docs = corpus()
    tf = [Counter(words(f"{d.title} {d.title} {d.text}")) for d in docs]  # the title counts twice
    df: Counter = Counter()
    for c in tf:
        df.update(c.keys())
    return docs, tf, dict(df), sum(sum(c.values()) for c in tf) / max(len(tf), 1)


def search(query: str, top: int = TOP) -> list[dict]:
    """The best documents for a question: {id, source, title, text}, best first; nothing when no word matches."""
    docs, tf, df, avg = _index()
    q = set(words(query))
    scored = []
    for d, c in zip(docs, tf, strict=True):
        length = sum(c.values())
        score = sum(math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5)) * c[w] * (K1 + 1)
                    / (c[w] + K1 * (1 - B + B * length / avg)) for w in q if w in c)
        if score > 0:
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return [{"id": d.id, "source": d.source, "title": d.title, "text": d.text[:SNIPPET]} for _, d in scored[:top]]
