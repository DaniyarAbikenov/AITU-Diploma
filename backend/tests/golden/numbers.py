"""The numbers of the whole API for three invented people, as JSON: what moving code must not change.

Runs in its own process on an empty database (the forecast's random numbers depend on the user id), with "today"
pinned. Rebuild after an intended change of the numbers: python -m tests.golden.numbers --write"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
FILE = HERE / "numbers.json"
API = "/api/v1"
TODAY = "2026-10-20"
# not numbers of the person: sessions, mail and letters, time stamps
SKIP = ("/auth/", "/admin/", "/support/", "/me/export", "/shares", "/shared", "/system/", "/assistant/messages", "/assistant/chat", "/assistant/mcp", "/insights/knowledge-base")
VOLATILE = re.compile(r"(createdAt|updatedAt|lastSeen|importedAt|uploadedAt|consentAt|savedAt|computedAt|token|email)$")
PARAMS = {"/dashboard/summary": ["?month=2026-09", "?month=2026-10"], "/obligations/dti-payments": ["?month=2026-09"],
          "/stories/month": ["?month=2026-09"], "/macro/city-prices": ["?city=Алматы"],
          "/forecast/balance": ["?days=30", "?days=90"], "/transactions": ["?limit=40", "?category=food&limit=10"],
          "/profile/basis": ["?month=2026-10"], "/radar": [""],
          "/money-plan/spend-check": ["?amount=5000"],
          "/reports/custom": ["?from=2026-07-01&to=2026-10-20&measure=expense&group=category&split=month"]}


def env() -> dict:
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "FIXTURE_FONT", "SYSTEMROOT", "TMPDIR")}
    return {**keep, "DATABASE_URL": f"sqlite:///{tempfile.mkdtemp()}/golden.db", "APP_AS_OF": TODAY, "MC_PATHS": "600",
            "JWT_SECRET": os.urandom(32).hex(), "RATE_LIMIT": "0", "REQUIRE_CONSENT": "0", "SEED_DEMO": "0",
            "RESPONSE_CACHE_SECONDS": "0", "NBK_RATES": "0", "PRICE_STATS": "0", "TZ": "UTC"}


def collect() -> dict:
    """In a fresh process: the modules read their settings when they are imported."""
    r = subprocess.run([sys.executable, "-m", "tests.golden.numbers", "--child"], env=env(), capture_output=True, text=True,
                       cwd=HERE.parent.parent, timeout=300)
    if r.returncode:
        raise RuntimeError(r.stderr[-4000:])
    return json.loads(r.stdout.rsplit("\n@@", 1)[1])


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items() if not VOLATILE.search(k)}
    return [clean(v) for v in x] if isinstance(x, list) else x


class Person:
    def __init__(self, client, name: str):
        self.c, self.name = client, name
        r = client.post(f"{API}/auth/register", json={"email": f"{name}@example.com", "password": "golden-test-12", "name": "Тест"})
        assert r.status_code == 201, r.text
        self.h = {"Authorization": f"Bearer {r.cookies['session']}"}

    def send(self, method: str, path: str, body=None):
        r = self.c.request(method, API + path, headers=self.h, json=body)
        assert r.status_code < 300, f"{self.name} {method} {path}: {r.status_code} {r.text}"
        return r.json()

    def post(self, path: str, **body):
        return self.send("POST", path, body)

    def statements(self) -> None:
        from datetime import date, timedelta

        from sqlalchemy import select

        from app.core.db import SessionLocal
        from app.models import User
        from app.parsers import synthetic
        from app.services import imports

        today = date.fromisoformat(TODAY)
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == f"{self.name}@example.com"))
            for bank, seed in (("kaspi", 4247), ("halyk", 4248)):
                st = synthetic.generate(bank, today - timedelta(days=300), today - timedelta(days=1), seed=seed)
                imports.import_statement(db, user, st, source="synthetic")


def steady(p: Person) -> list:
    """A year of statements, two salaries, rent, a loan, seasonal utilities, goals, an asset."""
    p.statements()
    for i in p.send("GET", "/income-sources"):
        p.send("PATCH", f"/income-sources/{i['id']}", {"confirmed": True})
    for o in p.send("GET", "/obligations"):
        p.send("PATCH", f"/obligations/{o['id']}", {"confirmed": True})
    loan = p.post("/obligations", name="Кредит на ремонт", kind="credit", amount=45_000, dayOfMonth=25, debtLeft=400_000,
                  debtLeftOn="2026-10-01", interestRate=24)
    p.post("/obligations", name="Отопление", kind="utility", amount=20_000, dayOfMonth=18,
           season=[1.8, 1.7, 1.4, 1, 0.5, 0.5, 0.5, 0.5, 0.6, 1.1, 1.5, 1.8])
    p.post("/planned-payments", name="Страховка", amount=120_000, dueOn="2027-03-01", repeat="yearly", mandatory=True)
    p.post("/planned-payments", name="Подарок", amount=40_000, dueOn="2026-11-12")
    p.post("/goals", name="Отпуск", target=900_000, saved=100_000, monthly=60_000, deadline="2027-08")
    p.post("/goals", name="Подушка", target=1_500_000, saved=200_000, monthly=0, deadline="2028-01", isReserve=True)
    g = next(x for x in p.send("GET", "/goals") if x["name"] == "Подушка")
    p.post(f"/goals/{g['id']}/contributions", amount=50_000, date="2026-10-08")
    p.post("/accounts", bank="Kaspi Bank", name="Депозит", kind="deposit", balance=700_000, balanceAsOf="2026-10-18", interestRate=14)
    p.post("/assets", name="Машина", kind="vehicle", value=4_000_000, valuedOn="2026-09-01")
    return [("POST", f"/loans/{loan['id']}/prepay", {"amount": 100_000, "mode": m}) for m in ("term", "payment")]


def short(p: Person) -> list:
    """No statements; payments and needs are above what is on the card, the income is late in the month."""
    p.post("/accounts", bank="Halyk Bank", name="Карта", kind="current", balance=60_000, balanceAsOf="2026-10-20")
    i = p.post("/income-sources", name="Зарплата", amount=250_000, dayOfMonth=10)
    p.send("PATCH", f"/income-sources/{i['id']}", {"confirmed": True})
    for name, kind, amount, day in (("Аренда", "rent", 130_000, 28), ("Рассрочка", "installment", 35_000, 25),
                                    ("Подписка", "subscription", 4_000, 22)):
        o = p.post("/obligations", name=name, kind=kind, amount=amount, dayOfMonth=day)
        p.send("PATCH", f"/obligations/{o['id']}", {"confirmed": True})
    p.post("/daily-needs", name="Еда", amount=3_000)
    return []


def foreign(p: Person) -> list:
    """Income and money in dollars, a range of income, operations typed by hand."""
    usd = p.post("/accounts", bank="Freedom Bank", name="Доллары", kind="current", currency="USD", balance=1_500, balanceAsOf="2026-10-15")
    kzt = p.post("/accounts", bank="Kaspi Bank", name="Карта", kind="current", balance=350_000, balanceAsOf="2026-10-15")
    i = p.post("/income-sources", name="Проект", amount=1_000, amountMin=700, amountMax=1_300, currency="USD", dayOfMonth=3)
    p.send("PATCH", f"/income-sources/{i['id']}", {"confirmed": True})
    for day, amount, who in (("2026-10-16", -12_500, "Magnum"), ("2026-10-17", -4_200, "Yandex Go"), ("2026-10-18", 30_000, "Возврат долга")):
        p.post("/transactions", accountId=kzt["id"], date=day, amount=amount, merchant=who)
    p.post("/transactions", accountId=usd["id"], date="2026-10-17", amount=-50, merchant="Hosting")
    p.post("/planned-payments", name="Курс", amount=300, currency="USD", dueOn="2026-12-01")
    return []


def child() -> dict:
    from fastapi.testclient import TestClient

    from app.explain import registry
    from app.main import app

    gets = [x for x, ops in app.openapi()["paths"].items() if "get" in ops and x.startswith(API)]
    out: dict = {}
    with TestClient(app) as c:
        c.event_hooks["response"].append(lambda _: c.cookies.clear())
        for build in (steady, short, foreign):
            p = Person(c, build.__name__)
            extra = build(p)
            got = out[p.name] = {}

            def ask(method: str, path: str, body=None, p=p, got=got) -> None:
                r = c.request(method, API + path, headers=p.h, json=body)
                key = f"{method} {path}" + (f" {json.dumps(body, ensure_ascii=False)}" if body else "")
                got[key] = {"status": r.status_code, "body": clean(r.json())}

            for full in gets:
                path = full.removeprefix(API)
                if "{" not in path and not path.startswith(SKIP):
                    for q in PARAMS.get(path, [""]):
                        ask("GET", path + q)
            refs = {"account": "/accounts", "goal": "/goals", "asset": "/assets", "obligation": "/obligations"}
            for d in registry.DEFS:
                items = p.send("GET", refs[d.param]) if d.param in refs else [{"id": "food"}] if d.param == "category" else [None]
                for x in items:
                    ask("GET", f"/explain/{d.id}" + (f"?ref={x['id']}" if x else ""))
            decisions = [{"type": "purchase", "amount": 300_000, "date": "2026-11-01", "months": 12},
                         {"type": "once", "amount": 50_000, "date": "2026-11-05", "direction": "income"},
                         {"type": "monthly", "amount": 20_000, "date": "2026-11-10"}]
            ask("POST", "/plan/compare", {"until": "2027-01-31", "variants": [{"decisions": []}, {"decisions": decisions}]})
            for shock in (c.get(f"{API}/scenarios/presets", headers=p.h).json()):
                ask("POST", "/scenarios/run", {"shocks": shock["shocks"], "days": 90})
            for method, path, body in extra:
                ask(method, path, body)
    return out


if __name__ == "__main__":
    if "--child" in sys.argv:
        result = child()
        print("\n@@" + json.dumps(result, ensure_ascii=False))
    else:
        assert "--write" in sys.argv, "python -m tests.golden.numbers --write"
        FILE.write_text(json.dumps(collect(), ensure_ascii=False, indent=0, sort_keys=True) + "\n")
