"""Turns an export of places (merchant, category_id, ops, users, p25, p50, p75, person_like) into seed for
backend/app/data/subcategories.json, only after a person has confirmed each place.

The export is private: keep it and the review list outside the repository. No names of people or sole proprietors
get into the catalogue, only brands.

    1. python scripts/seed_subcategories_from_aggregate.py review ~/…/merchant-aggregate-all.csv
       writes merchant-seed-review.csv next to the export: brand, suggested subcategory, empty column "confirm"
    2. put "да" in "confirm" for the places you agree with (and fix "sub" where needed)
    3. python scripts/seed_subcategories_from_aggregate.py apply ~/…/merchant-seed-review.csv
       adds confirmed brands to the catalogue; typical tickets come only from places with 20+ payments
"""
import csv
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.domain.categorization import normalize  # noqa: E402
from app.services import merchant_hints  # noqa: E402

CATALOG = ROOT / "backend/app/data/subcategories.json"
MIN_TICKET_OPS = 20
COLUMNS = ["brand", "category", "sub", "ops", "users", "p25", "p50", "p75", "confirm", "note"]
YES = {"да", "yes", "y", "+", "1"}
_LEGAL = re.compile(r"^\s*(ип|тоо|ip|too|жк|ао)\b[\s.]*", re.IGNORECASE)


def brand(name: str) -> str | None:
    """The brand in a merchant name, or None when only a person or a legal form is there."""
    text = " ".join(name.split())
    if not _LEGAL.match(text):
        return text or None
    quoted = re.search(r"[\"«“']([^\"»”']{2,})[\"»”']", text)
    if quoted:
        return quoted.group(1).strip()
    if text.lstrip().lower().startswith(("ип", "ip")):
        return None  # «ИП Фамилия Имя»: a surname is not a brand
    return _LEGAL.sub("", text) or None


def _number(value: str | None) -> float:
    try:
        return float(str(value).replace(" ", "").replace(",", "."))
    except ValueError:
        return 0.0


def plain(name: str) -> str:
    """The text the catalogue is matched against: the app's normal form without branch numbers."""
    return " ".join(re.sub(r"[#№]?\b\d+\b", " ", normalize(name)).split())


def places(rows: list[dict]) -> tuple[list[dict], int]:
    """Variants of one brand merged; the second value is how many rows were left out as people."""
    groups: dict[tuple[str, str], dict] = {}
    skipped = 0
    for row in rows:
        name = brand(row.get("merchant", ""))
        if str(row.get("person_like", "")).strip().lower() in ("true", "1", "yes", "да") or name is None:
            skipped += 1
            continue
        key = merchant_hints.key(name) or plain(name)  # the app's way to see two spellings as one place
        if not key or not plain(name):
            skipped += 1
            continue
        g = groups.setdefault((key, row.get("category_id", "")), {"brand": plain(name), "category": row.get("category_id", ""),
                                                                 "ops": 0, "users": 0, "q": []})
        ops = int(_number(row.get("ops")))
        g["ops"] += ops
        g["users"] = max(g["users"], int(_number(row.get("users"))))
        g["q"].append((ops, _number(row.get("p25")), _number(row.get("p50")), _number(row.get("p75"))))
    out = []
    for g in groups.values():
        weight = sum(q[0] for q in g["q"]) or 1
        for i, field in enumerate(("p25", "p50", "p75"), start=1):
            g[field] = round(sum(q[0] * q[i] for q in g["q"]) / weight)
        del g["q"]
        out.append(g)
    return sorted(out, key=lambda g: -g["ops"]), skipped


def suggest(catalog: dict, name: str, category: str) -> str:
    """The longest word of the category's catalogue found in the name; empty when nothing or two match."""
    best: dict[str, int] = {}
    for group in catalog["categories"]:
        for s in group["subcategories"]:
            if category and group["key"] != category:
                continue
            for word in (*s["keywords"], *s["merchant_seed"]):
                w = normalize(word)
                if w and w in f"{normalize(name)} ":
                    best[s["id"]] = max(best.get(s["id"], 0), len(w))
    if not best:
        return ""
    size = max(best.values())
    winners = [k for k, v in best.items() if v == size]
    return winners[0] if len(winners) == 1 else ""


def review(source: Path, catalog_path: Path = CATALOG) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    with source.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    found, skipped = places(rows)
    target = source.with_name("merchant-seed-review.csv")
    if ROOT in target.resolve().parents:
        raise SystemExit("Держите выгрузку и список на проверку вне репозитория")
    seeded = {normalize(w) for g in catalog["categories"] for s in g["subcategories"] for w in s["merchant_seed"]}
    counts = {"rows": len(rows), "skipped": skipped, "places": len(found), "seeded": 0, "suggested": 0, "without": 0}
    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        for g in found:
            g["sub"] = suggest(catalog, g["brand"], g["category"])
            known = normalize(g["brand"]) in seeded
            g["note"] = "уже в сиде" if known else ""
            counts["seeded" if known else "suggested" if g["sub"] else "without"] += 1
            writer.writerow({**g, "confirm": ""})
    counts["review"] = str(target)
    return counts


def apply(reviewed: Path, catalog_path: Path = CATALOG) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    subs = {s["id"]: s for g in catalog["categories"] for s in g["subcategories"]}
    with reviewed.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if str(r.get("confirm", "")).strip().lower() in YES]
    added, tickets = 0, {}
    for r in rows:
        name, sub = brand(r["brand"]), subs.get(r.get("sub", "").strip())
        if name is None or sub is None:
            print(f"пропущено (нет бренда или подкатегории): строка про «{r.get('sub')}»")
            continue
        if normalize(name) not in {normalize(w) for w in sub["merchant_seed"]}:
            sub["merchant_seed"].append(normalize(name))
            added += 1
        if int(_number(r.get("ops"))) >= MIN_TICKET_OPS and _number(r.get("p50")) > 0:
            tickets.setdefault(sub["id"], []).append(_number(r["p50"]))
    for sub_id, values in tickets.items():
        ticket = subs[sub_id]["ticket"] or {"sigma": 0.5}
        ticket["median_minor"] = int(round(statistics.median(values))) * 100
        subs[sub_id]["ticket"] = ticket
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"confirmed": len(rows), "added": added, "tickets": len(tickets)}


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("review", "apply"):
        raise SystemExit(__doc__)
    path = Path(sys.argv[2]).expanduser()
    print(review(path) if sys.argv[1] == "review" else apply(path))
