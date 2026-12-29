"""Load a newer seller base file: python -m app.seller_base_cli path/to/name_index.csv (the table is replaced)."""
import sys
from pathlib import Path

from app.core.db import SessionLocal
from app.services import seller_base

if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else seller_base.DATA
    with SessionLocal() as db:
        print(f"{seller_base.load(db, path)} rows loaded from {path}")
