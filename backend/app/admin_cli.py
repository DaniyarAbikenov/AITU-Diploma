"""Kept for old instructions: `python -m app.admin_cli --email x` is the same as `python -m app.make_admin x`."""
import sys

from app.make_admin import main

if __name__ == "__main__":
    sys.exit(main())
