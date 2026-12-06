"""Creates or promotes an administrator. The password is never an argument or a file in the repository:

    ADMIN_PASSWORD='...' python -m app.admin_cli --email admin@example.com [--name "Администратор"]

Without ADMIN_PASSWORD the password is asked for in the terminal. An existing user is promoted and keeps the password."""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core import passwords
from app.core.db import Base, SessionLocal, engine
from app.core.migrate import add_missing_columns
from app.core.security import hash_password
from app.models import User


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", default="Администратор")
    args = ap.parse_args(argv)
    email = args.email.strip().lower()
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        if u is None:
            pw = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Пароль: ")
            if why := passwords.problem_with(pw, email):
                print(why, file=sys.stderr)
                return 1
            u = User(email=email, name=args.name, password_hash=hash_password(pw), role="admin")
            db.add(u)
        else:
            u.role, u.is_active = "admin", True
        db.commit()
    print(f"{email}: администратор")
    return 0


if __name__ == "__main__":
    sys.exit(main())
