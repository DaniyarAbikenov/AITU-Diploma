"""Estimate of the dollar's daily volatility from the official National Bank rates saved in evaluation/data/kz-macro.json,
against the assumption `limit.fx_daily_sd` = 0,6 % a day of the daily limit (task 5.5 of the macro backlog).

    PYTHONPATH=backend python -m evaluation.fx_daily_sd
"""
import json
from datetime import date
from pathlib import Path

from app.services import fx_vol

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    raw = json.loads((ROOT / "evaluation" / "data" / "kz-macro.json").read_text())
    pts = sorted((date.fromisoformat(k), v) for k, v in raw["usdkzt"].items())
    got = fx_vol.estimate(pts)
    print(f"точек: {len(pts)}, с {pts[0][0]} по {pts[-1][0]}")
    if got is None:
        print("мало пар для оценки")
        return
    print(f"оценка: {got[0] * 100:.2f} % в день по {got[1]} парам (допущение приложения: 0,60 %)")
    for year in sorted({d.year for d, _ in pts}):
        part = fx_vol.estimate([p for p in pts if p[0].year == year])
        print(f"  {year}: " + (f"{part[0] * 100:.2f} % ({part[1]} пар)" if part else "мало пар"))


if __name__ == "__main__":
    main()
