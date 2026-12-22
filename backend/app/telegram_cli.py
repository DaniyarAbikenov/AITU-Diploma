"""The webhook of the bot from the command line.

    python -m app.telegram_cli set-webhook https://example.kz   tell Telegram where to send updates
    python -m app.telegram_cli info                             what Telegram knows (errors of delivery included)
    python -m app.telegram_cli delete-webhook

The token and the secret are read from the environment (TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET), never typed."""
import argparse
import json
import sys

import httpx

from app.core.config import settings
from app.services.telegram_api import API


def _call(method: str, **params) -> dict:
    try:
        r = httpx.post(f"{API}/bot{settings.telegram_token}/{method}", json=params, timeout=20)
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        return {"ok": False, "description": type(e).__name__}  # the text of the error holds the token


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="app.telegram_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set-webhook")
    s.add_argument("base_url", help="public address of the site, https://...")
    sub.add_parser("info")
    sub.add_parser("delete-webhook")
    args = ap.parse_args(argv)
    if not settings.telegram_token:
        print("TELEGRAM_BOT_TOKEN не задан")
        return 1
    if args.cmd == "set-webhook":
        if not args.base_url.startswith("https://") or not settings.telegram_webhook_secret:
            print("Нужны https-адрес и TELEGRAM_WEBHOOK_SECRET")
            return 1
        out = _call("setWebhook", url=args.base_url.rstrip("/") + "/api/v1/telegram/webhook",
                    secret_token=settings.telegram_webhook_secret, allowed_updates=["message", "callback_query"],
                    max_connections=10)
    elif args.cmd == "info":
        out = _call("getWebhookInfo")
    else:
        out = _call("deleteWebhook")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
