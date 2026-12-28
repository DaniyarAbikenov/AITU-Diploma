"""The entry point for reading a statement in the browser (Pyodide, frontend/src/shared/lib/parse-worker.ts).

It runs the same parsers as the server and gives back what `POST /imports/parsed` takes. Every operation carries its text
twice: `merchant` as the bank printed it and `masked` with the names and numbers cut (parsers/redact.py). Both stay in the
browser; the person chooses which one is sent. Nothing here touches the network or the disk."""
import json

from app.parsers.redact import mask_merchant
from app.parsers.registry import pick_parser


def _error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message[:300]}}


def read(data: bytes, bank: str = "") -> dict:
    """{"ok": statement} or {"error": {"code", "message"}}. The codes: unreadable (not a PDF the parser can open), bank
    (no parser for it), certificate (a debt certificate: the server reads those), empty, failed (a bug in a parser)."""
    try:
        parsed = pick_parser(data, bank)().parse(data)
    except LookupError as e:
        return _error("bank", str(e))
    except NotImplementedError:
        return _error("bank", "Разбор выписок этого банка ещё не реализован")
    except ValueError as e:
        return _error("unreadable", str(e))
    except Exception as e:  # a bug in a parser: the browser offers the server, with the person's consent
        return _error("failed", f"{type(e).__name__}: {e}")
    if parsed.contracts:
        return _error("certificate", "Это справка о задолженности: её читает сервер")
    if not parsed.rows:
        return _error("empty", "В выписке не нашлось операций")
    rows = [{"bookedOn": r.booked_on.isoformat(), "amountMinor": r.amount_minor, "merchant": r.merchant,
             "masked": mask_merchant(r.merchant), "currency": r.currency, "internal": r.internal, "ref": r.ref,
             "category": r.category, "deal": r.deal} for r in parsed.rows]
    return {"ok": {
        "bank": parsed.bank, "accountName": parsed.account_name, "rows": rows,
        "closingBalanceMinor": parsed.closing_balance_minor, "openingBalanceMinor": parsed.opening_balance_minor,
        "periodFrom": parsed.period_from.isoformat() if parsed.period_from else None,
        "periodTo": parsed.period_to.isoformat() if parsed.period_to else None,
        "currency": parsed.currency, "accountMask": parsed.account_mask, "accountKind": parsed.account_kind,
        "regularTopup": parsed.regular_topup, "warnings": parsed.warnings, "notes": parsed.notes}}


def read_json(data: bytes, bank: str = "") -> str:
    return json.dumps(read(data, bank), ensure_ascii=False)
