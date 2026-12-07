"""python -m app.scenario_catalog build|validate|load  (load writes into DATABASE_URL; running it twice changes nothing)."""
import json
import sys

from app.scenario_catalog import build, loader
from app.scenario_catalog.schema import validate_file


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "validate"
    if cmd == "build":
        d = build.build()
        print(f"{len(d['scenarios'])} scenarios, {sum(1 for s in d['scenarios'] if s['calc'])} with a calculation")
        return 0
    if cmd == "validate":
        r = validate_file(json.loads(loader.PATH.read_text(encoding="utf-8")))
        print("ok" if r["ok"] else json.dumps(r["errors"][:20], ensure_ascii=False, indent=1), f"({r['total']} records)")
        return 0 if r["ok"] else 1
    if cmd == "load":
        from app.core.db import Base, SessionLocal, engine
        from app.core.migrate import add_missing_columns

        Base.metadata.create_all(engine)
        add_missing_columns(engine)
        with SessionLocal() as db:
            r = loader.load_catalog(db)
        print(json.dumps({k: v for k, v in r.items() if k != "errors"} | {"errors": r["errors"][:20]}, ensure_ascii=False))
        return 0 if r["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
