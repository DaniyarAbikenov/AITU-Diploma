"""The script that turns an export of places into seed (scripts/seed_subcategories_from_aggregate.py), on made-up rows."""
import csv
import importlib.util
import json
import shutil
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/seed_subcategories_from_aggregate.py"
spec = importlib.util.spec_from_file_location("seed_from_aggregate", SCRIPT)
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


def test_people_are_left_out_and_only_confirmed_brands_are_added(tmp_path):
    source = tmp_path / "merchant-aggregate-all.csv"
    with source.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["merchant", "category_id", "ops", "users", "p25", "p50", "p75", "person_like"])
        w.writerow(["Coffee Lab 12", "cafe", 30, 2, 900, 1100, 1300, "false"])
        w.writerow(['ИП "Уютный двор"', "cafe", 5, 1, 2000, 2500, 3000, "false"])
        w.writerow(["ИП Тестов Тест Тестович", "cafe", 9, 1, 1, 2, 3, "false"])
        w.writerow(["Тестова Т.", "other", 4, 1, 1, 2, 3, "true"])
    counts = seed.review(source)
    assert counts["skipped"] == 2 and counts["places"] == 2 and counts["suggested"] == 1
    reviewed = Path(counts["review"])
    text = reviewed.read_text(encoding="utf-8")
    assert "Тестов" not in text and "уютный" in text.lower()

    catalog = tmp_path / "subcategories.json"
    shutil.copy(seed.CATALOG, catalog)
    assert seed.apply(reviewed, catalog) == {"confirmed": 0, "added": 0, "tickets": 0}
    rows = list(csv.DictReader(reviewed.open(encoding="utf-8")))
    for r in rows:
        r["confirm"], r["sub"] = "да", r["sub"] or "cafe.lunch"
    with reviewed.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, seed.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    result = seed.apply(reviewed, catalog)
    assert result == {"confirmed": 2, "added": 2, "tickets": 1}
    subs = {s["id"]: s for g in json.loads(catalog.read_text())["categories"] for s in g["subcategories"]}
    assert subs["cafe.coffee"]["ticket"]["median_minor"] == 110_000  # 30 payments: enough for a typical ticket
    assert subs["cafe.lunch"]["ticket"]["median_minor"] == 350_000  # 5 payments: not enough
