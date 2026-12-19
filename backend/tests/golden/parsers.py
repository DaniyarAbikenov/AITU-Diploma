"""What every statement parser returns for its synthetic file, as JSON. Rebuild: python -m tests.golden.parsers"""
import json
from dataclasses import asdict
from pathlib import Path

FILE = Path(__file__).with_name("parsers.json")


def files() -> dict:
    from tests import (
        deposit_fixture,
        forte_fixture,
        freedom_fixture,
        halyk_fixture,
        kaspi_business_fixture,
        kaspi_debt_fixture,
        kaspi_fixture,
        otbasy_fixture,
    )

    return {
        "kaspi_gold": kaspi_fixture.build_pdf,
        "kaspi_gold_wrong_balance": lambda: kaspi_fixture.build_pdf(closing="458 000,00"),
        "kaspi_gold_with_certificate": lambda: kaspi_fixture.build_pdf(certificate=True),
        "kaspi_deposit": kaspi_fixture.build_deposit_pdf,
        "kaspi_business_kzt": kaspi_business_fixture.build_pdf,
        "kaspi_business_usd": lambda: kaspi_business_fixture.build_pdf("USD"),
        "kaspi_debt": kaspi_debt_fixture.build_pdf,
        "halyk": halyk_fixture.halyk_pdf,
        "halyk_wrong_totals": lambda: halyk_fixture.halyk_pdf(spent="-99 000,00"),
        "freedom": freedom_fixture.build_pdf,
        "forte": forte_fixture.forte_pdf,
        "forte_deposit": deposit_fixture.forte_deposit_pdf,
        "bcc": deposit_fixture.bcc_pdf,
        "eurasian": forte_fixture.eurasian_pdf,
        "otbasy": otbasy_fixture.otbasy_pdf,
    }


def results() -> dict:
    from app.parsers.registry import pick_parser

    out = {}
    for name, build in files().items():
        data = build()
        parser = pick_parser(data)
        st = parser().parse(data)
        out[name] = {"parser": parser.__name__, "statementKey": st.statement_key, **asdict(st)}
    return json.loads(json.dumps(out, default=str))


if __name__ == "__main__":
    FILE.write_text(json.dumps(results(), ensure_ascii=False, indent=1) + "\n")
