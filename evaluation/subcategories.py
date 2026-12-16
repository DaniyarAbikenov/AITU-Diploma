"""How accurate is "what is inside a category" (research/subcategories)? A synthetic check, not a study of people.

Every synthetic person has a true subcategory for every payment. The estimator sees only amounts, some known places
and the answers of a noisy respondent. The generator is deliberately not the estimator's own model: personal tickets
differ from the catalogue, people judge by how often they buy rather than by money, forget things and name wrong ones.

    python evaluation/subcategories.py            # writes research/subcategories/eval-results.md
"""
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import json  # noqa: E402

from app.engine.categorization import normalize  # noqa: E402,F401  (same text rules as the app)
from app.services import subcategory_estimate as est  # noqa: E402

CATALOG = json.loads((ROOT / "backend/app/data/subcategories.json").read_text(encoding="utf-8"))["categories"]
PEOPLE = 400  # per category
SEED = 20261216
P = est.Params()
MODES = ("uniform", "answers", "places", "amounts", "full")
NAMES = {"uniform": "поровну (baseline)", "answers": "только ответы", "places": "только места",
         "amounts": "типичные доли + суммы, без ответов и мест", "full": "всё вместе"}


def person(rng, group):
    subs = group["subcategories"]
    typical = np.array([s["typical_share"] for s in subs], dtype=float)
    # frequencies of this person: around the typical ones, far from them for many
    freq = rng.dirichlet(typical / typical.sum() * 3 + 0.05)
    ticket = np.array([((s["ticket"] or {}).get("median_minor") or 500_000) * math.exp(rng.normal(0, 0.35))
                       for s in subs])
    n = int(rng.integers(12, 60))
    true = rng.choice(len(subs), size=n, p=freq)
    amounts = np.maximum(ticket[true] * np.exp(rng.normal(0, 0.45, n)), 10_000).astype(int)
    if group["basket"]:  # one payment is a mix of goods: the amount says little about the subcategory
        amounts = (np.exp(rng.normal(math.log(700_000), 0.6, n))).astype(int)
    # the share of payments whose place is known differs a lot between people
    named = rng.random(n) < rng.beta(2, 3)
    return true, amounts, named, ticket, freq


def respondent(rng, freq, ticket):
    """Says what they buy by frequency, with mistakes."""
    seen = freq * np.exp(rng.normal(0, 0.5, len(freq)))
    order = np.argsort(-seen)
    levels = {}
    star = int(order[0])
    levels[star] = 2
    for i in range(len(freq)):
        if i == star:
            continue
        real = freq[i] > 0.1
        if rng.random() < (0.75 if real else 0.08):
            levels[i] = 1
    tickets = {}
    for i in list(levels)[:2]:
        if rng.random() < 0.5:
            tickets[i] = int(ticket[i] * math.exp(rng.normal(0, 0.25)) // 10_000 * 10_000) or None
    return levels, tickets


def run(group, mode, data, seed):
    subs = group["subcategories"]
    true, amounts, named, _, _ = data["person"]
    levels, tickets = data["answers"]
    use_answers = mode in ("answers", "full")
    use_places = mode in ("places", "full")
    use_amounts = mode in ("amounts", "full") and not group["basket"]
    items = []
    for i, s in enumerate(subs):
        median = (tickets.get(i) if use_answers else None) or (s["ticket"] or {}).get("median_minor")
        share = 1 / len(subs) if mode in ("uniform", "places") else s["typical_share"]
        items.append(est.Sub(s["id"], median if use_amounts else None, share,
                             levels.get(i, 0) if use_answers and levels else None))
    ops = [est.Op(int(a), subs[t]["id"] if use_places and k else None) for t, a, k in zip(true, amounts, named)]
    return est.estimate(items, ops, P, seed)


def main() -> None:
    rows = {}
    for group in CATALOG:
        rng = np.random.default_rng([SEED, len(rows)])
        subs = group["subcategories"]
        stats = {m: {"top": 0, "mae": [], "covered": 0, "cells": 0, "claimed": 0, "right": 0} for m in MODES}
        for k in range(PEOPLE):
            p = person(rng, group)
            data = {"person": p, "answers": respondent(rng, p[4], p[3])}
            money = np.bincount(p[0], weights=p[1], minlength=len(subs))
            truth = money / money.sum()
            for mode in MODES:
                lines = run(group, mode, data, SEED + k)
                named = lines[:-1]
                shares = np.array([x.share for x in named])
                st = stats[mode]
                st["top"] += int(shares.argmax() == truth.argmax())
                st["mae"].append(float(np.abs(shares - truth).mean()))
                st["covered"] += int(sum(x.low - 1e-9 <= t <= x.high + 1e-9 for x, t in zip(named, truth)))
                st["cells"] += len(subs)
                best = est.top(lines, rank_stable=0.7, fact_threshold=0.7, basket=group["basket"],
                               answers=len(data["answers"][0]) if mode in ("answers", "full") else 0)
                if best is not None:
                    st["claimed"] += 1
                    st["right"] += int(best.sub_id == subs[int(truth.argmax())]["id"])
        rows[group["key"]] = stats

    out = ["# Точность оценки «что внутри категории» на синтетике", "",
           f"Скрипт: `evaluation/subcategories.py`, {PEOPLE} синтетических людей на категорию, seed {SEED}. "
           "Это проверка алгоритма на придуманных данных, а не измерение на людях.", "",
           "Что заложено в генератор: личные доли далеки от типичных, личный чек отличается от каталожного, "
           "человек судит по частоте покупок, а не по сумме, забывает часть и называет лишнее, место известно "
           "в среднем у 40 % операций, в продуктах один платёж состоит из разных товаров.", "",
           "Метрики: «крупнейшая» — угадана ли самая крупная по деньгам подкатегория; MAE — средняя ошибка доли в "
           "процентных пунктах; покрытие — как часто истинная доля попала в показанный диапазон P10–P90 "
           "(цель 80 %); «названа» — в скольких случаях приложение решилось написать «больше всего», и как часто "
           "при этом было право.", ""]
    total = {m: {"top": 0, "mae": [], "covered": 0, "cells": 0, "claimed": 0, "right": 0} for m in MODES}
    for stats in rows.values():
        for m, st in stats.items():
            for key, value in st.items():
                total[m][key] += value

    def table(stats, people):
        lines = ["| Способ | Крупнейшая | MAE, п. п. | Покрытие диапазона | Названа | Из названных верно |",
                 "|---|---|---|---|---|---|"]
        for m in MODES:
            st = stats[m]
            right = f"{st['right'] / st['claimed']:.0%}" if st["claimed"] else "—"
            lines.append(f"| {NAMES[m]} | {st['top'] / people:.0%} | {100 * np.mean(st['mae']):.1f} | "
                         f"{st['covered'] / st['cells']:.0%} | {st['claimed'] / people:.0%} | {right} |")
        return lines

    out += [f"## Все категории ({len(rows)})", ""] + table(total, PEOPLE * len(rows)) + [""]
    out += ["## Всё вместе по категориям", "",
            "| Категория | Крупнейшая | MAE, п. п. | Покрытие | Названа | Из названных верно |", "|---|---|---|---|---|---|"]
    for key, stats in rows.items():
        st = stats["full"]
        right = f"{st['right'] / st['claimed']:.0%}" if st["claimed"] else "—"
        out.append(f"| {key} | {st['top'] / PEOPLE:.0%} | {100 * np.mean(st['mae']):.1f} | "
                   f"{st['covered'] / st['cells']:.0%} | {st['claimed'] / PEOPLE:.0%} | {right} |")
    (ROOT / "research/subcategories/eval-results.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
