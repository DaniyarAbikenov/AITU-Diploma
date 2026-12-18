"""Mail from the command line.

    python -m app.mail_cli status              what is set and what is missing (no password is shown)
    python -m app.mail_cli test you@example.com [--lang ru|en|kk]   one test letter, straight to the mail server
    python -m app.mail_cli process             send the queue once

The test works before the switch `mail.enabled` is turned on: it is how the data from the mail provider is checked."""
import argparse
import json
import sys

from app.core.db import Base, SessionLocal, engine
from app.models import EmailOutbox  # noqa: F401  (registers the table)
from app.services import mail


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="app.mail_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("process")
    t = sub.add_parser("test")
    t.add_argument("to")
    t.add_argument("--lang", default="ru", choices=("ru", "en", "kk"))
    args = ap.parse_args(argv)
    Base.metadata.create_all(engine)
    if args.cmd == "test":
        try:
            mail.send_test(args.to, args.lang)
        except mail.MailError as exc:
            print(f"Не отправлено: {exc}")
            return 1
        print(f"Отправлено на {args.to}")
        return 0
    with SessionLocal() as db:
        if args.cmd == "status":
            print(json.dumps(mail.status(db), ensure_ascii=False, indent=2))
        else:
            print(f"Отправлено писем: {mail.process(db)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
