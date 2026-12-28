"""Packs the statement parsers into frontend/public/parse/parsers.json: the files the browser's Python runs.

  python scripts/pack_parsers.py          write the bundle
  python scripts/pack_parsers.py --check  fail if the committed bundle is not what the parsers are now (CI does this)

Only parsers and what they import. The bundle is committed because the frontend image is built without the backend."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
OUT = ROOT / "frontend" / "public" / "parse" / "parsers.json"
PARSERS = ("base", "pdf", "registry", "bcc", "eurasian", "forte", "forte_deposit", "freedom", "halyk", "kaspi",
           "kaspi_business", "kaspi_debt", "otbasy", "redact", "device")
FILES = {"app/__init__.py": "", "app/parsers/__init__.py": "", "app/domain/__init__.py": ""}
SOURCES = [f"app/parsers/{n}.py" for n in PARSERS] + ["app/catalog.py", "app/domain/categorization.py",
                                                       "app/domain/keyword_dictionary.py", "app/data/merchant_keywords.csv"]


def bundle() -> str:
    files = dict(FILES)
    for rel in SOURCES:
        files[rel] = (APP / rel.removeprefix("app/")).read_text(encoding="utf-8")
    return json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    text = bundle()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            sys.exit("frontend/public/parse/parsers.json is out of date: run python scripts/pack_parsers.py")
        print("parsers.json is fresh")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8")
        print(f"{OUT.relative_to(ROOT)}: {len(text) // 1024} KB, {len(SOURCES)} files")
