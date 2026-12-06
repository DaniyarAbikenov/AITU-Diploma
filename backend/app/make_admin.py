"""Makes a person an administrator. Run on the server (locally, or in the Render shell / a one-off job):

    python -m app.make_admin admin@example.com

An existing user is promoted and keeps the password. A new one is created: the password is asked for twice in the
terminal (it is never an argument). For automation ADMIN_PASSWORD may be set in the environment instead."""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.db import Base, SessionLocal, engine
from app.core.migrate import add_missing_columns
from app.models import User
from app.services.admin_bootstrap import AdminSetupError, ensure_admin


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Create or promote an administrator")
    ap.add_argument("email", nargs="?")
    ap.add_argument("--email", dest="email_opt", help="same as the positional email")
    ap.add_argument("--name", default="Администратор", help="display name of a new user")
    args = ap.parse_args(argv)
    email = (args.email or args.email_opt or "").strip().lower()
    if not email:
        ap.error("an email is required")
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        password = None
        if db.scalar(select(User.id).where(User.email == email)) is None:
            password = os.getenv("ADMIN_PASSWORD")
            if not password:
                password = getpass.getpass("Пароль нового администратора: ")
                if getpass.getpass("Ещё раз: ") != password:
                    print("Пароли не совпадают", file=sys.stderr)
                    return 1
        try:
            result = ensure_admin(db, email, password, name=args.name)
        except AdminSetupError as e:
            print(e, file=sys.stderr)
            return 1
    print(f"{email}: {dict(created='создан администратор', promoted='повышен до администратора', unchanged='уже администратор')[result]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
