"""Writes the synthetic statements and what the server's own reader gives for them: the corpus that
frontend/scripts/parse-parity.mjs runs through Pyodide to show that the browser reads them the same way.

  cd backend && python -m tests.parity_corpus <folder>"""
import json
import sys
from pathlib import Path

from app.parsers.device import read
from tests.test_parser_bundle import CASES


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    want = {}
    for name, (build, bank) in CASES.items():
        data = build()
        (out / f"{name}.pdf").write_bytes(data)
        want[name] = {"bank": bank, "result": read(data, bank)}
    (out / "expected.json").write_text(json.dumps(want, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"{len(want)} statements in {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
