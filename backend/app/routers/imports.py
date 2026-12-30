"""Statement imports."""
import re
import time
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.catalog import CATEGORIES
from app.core import logs
from app.core.config import as_of, demo_allowed
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId
from app.core.money import to_major
from app.core.ratelimit import hit
from app.core.security import current_user
from app.deps import gate
from app.models import User
from app.parsers import sandbox, synthetic
from app.parsers.base import ParsedRow, ParsedStatement
from app.parsers.redact import mask_statement
from app.schemas import (
    CoverageOut,
    ImportAccountOption,
    ImportItemOut,
    ImportJsonIn,
    ImportPreviewOut,
    ImportReportOut,
    ImportUndoOut,
    Ok,
    ParsedStatementIn,
    StatementLinkIn,
    StatementLinkOut,
)
from app.services import account_edit, debt_certificate, imports, problems, research_share, statements
from app.services.statements import report

router = APIRouter(tags=["data"])

MAX_UPLOAD = 10 * 1024 * 1024

SYNTHETIC_DAYS = 130


async def _parse_upload(request: Request, db: Session, u: User):
    hit(db, [(40, ("upload", str(u.id)))])  # parsing a PDF costs a process: one person cannot keep them all busy
    form = await request.form()
    bank, file = str(form.get("bank", "")), form.get("file")
    if not isinstance(file, UploadFile):
        raise ApiError(422, "Выберите PDF-файл выписки")
    # for the admin's list of failed imports: the bank the person chose, never anything from the file
    request.state.note = f"bank={bank}" if re.fullmatch(r"[A-Za-zА-Яа-яЁё ]{2,30}", bank) else None
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, "Файл больше 10 МБ")
    # the file is kept for the administrator only when the person ticked «send the file for analysis» (keepFile=1)
    request.state.upload = (data, getattr(file, "filename", None), bank) if str(form.get("keepFile", "")) == "1" else (None, None, bank)
    try:
        parsed = await sandbox.parse(data, bank)
        # mask=1: names, ИИН, IBAN and phones are cut before the rows are stored (parsers/redact.py)
        return (mask_statement(parsed) if str(form.get("mask", "")) == "1" else parsed), form
    except sandbox.Busy:
        raise ApiError(429, "Сейчас разбираются другие выписки. Повторите через минуту.", headers={"Retry-After": "60"}) from None
    except sandbox.ParseTimeout:
        _keep_failure(request, u, 422, "разбор занял больше положенного времени")
        raise ApiError(422, f"Разбор выписки занял больше {sandbox.TIMEOUT} с и был остановлен. Загрузите выписку по частям (например, по месяцам)") from None
    except LookupError as e:
        _keep_failure(request, u, 422, str(e))
        raise ApiError(422, str(e)) from None
    except NotImplementedError:
        _keep_failure(request, u, 501, "разбор выписок этого банка не реализован")
        raise ApiError(501, "Выписки этого банка пока не читаем. Добавьте операции вручную и напишите нам, какой банк нужен.") from None
    except ValueError as e:
        _keep_failure(request, u, 422, f"не удалось прочитать выписку: {e}")
        raise ApiError(422, f"Не удалось прочитать выписку: {e}") from None
    except Exception as e:  # a bug in a parser: the file is the evidence, then the error goes on to the error log
        _keep_failure(request, u, 500, f"{type(e).__name__}: {e}")
        raise


def _keep_failure(request: Request, u: User, status: int, reason: str, context: dict | None = None) -> None:
    """The administrator can open the file of a failed upload later (services/problems.py)."""
    data, name, bank = getattr(request.state, "upload", (None, None, None))
    kind = "preview" if request.url.path.endswith("/preview") else "import"
    problems.capture(u.id, kind, status=status, reason=reason, bank=bank, data=data, file_name=name,
                     request_id=getattr(request.state, "request_id", None), context=context)


@router.get("/coverage", response_model=CoverageOut)
def statement_coverage(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Periods of the imported statements by account: gaps between them, quiet stretches, and whether the history
    is long enough for the forecast's probabilities."""
    return statements.statement_coverage(db, u)


@router.post("/imports/preview", response_model=ImportPreviewOut, dependencies=[Depends(gate("imports"))])
async def preview_import(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Parse a PDF without saving anything: which bank and account (number mask from the header), how many operations,
    and which of the user's accounts it would go to. The user confirms or picks another account before importing."""
    parsed, _ = await _parse_upload(request, db, u)
    return _preview_of(parsed, db, u, request)


KNOWN_CATEGORIES = frozenset(c[0] for c in CATEGORIES)


def _from_device(body: ParsedStatementIn) -> ParsedStatement:
    """The statement the browser read, as the parsers' own object. Whatever the browser sent is checked by the schema;
    a category that is not in the list is dropped (the keywords decide), as is a date that is not a date."""
    rows = [ParsedRow(booked_on=date.fromisoformat(r.bookedOn), amount_minor=r.amountMinor, merchant=r.merchant.strip(),
                      currency=r.currency, internal=r.internal, ref=r.ref, deal=r.deal,
                      category=r.category if r.category in KNOWN_CATEGORIES else None) for r in body.rows]
    return ParsedStatement(
        bank=body.bank, account_name=body.accountName, rows=rows, closing_balance_minor=body.closingBalanceMinor,
        period_from=date.fromisoformat(body.periodFrom) if body.periodFrom else None,
        period_to=date.fromisoformat(body.periodTo) if body.periodTo else None,
        warnings=list(body.warnings), opening_balance_minor=body.openingBalanceMinor, currency=body.currency,
        account_mask=body.accountMask, account_kind=body.accountKind, regular_topup=body.regularTopup,
        notes=list(body.notes))


@router.post("/imports/parsed/preview", response_model=ImportPreviewOut, dependencies=[Depends(gate("imports")), Depends(gate("imports_local"))])
def preview_parsed(body: ParsedStatementIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The same preview for a statement that was read in the browser: no file ever reaches the server."""
    hit(db, [(40, ("upload", str(u.id)))])
    return _preview_of(_from_device(body), db, u, None)


@router.post("/imports/parsed", response_model=ImportReportOut, status_code=201, dependencies=[Depends(gate("imports")), Depends(gate("imports_local"))])
def import_parsed(body: ParsedStatementIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Import the operations read in the browser. `accountId` is "auto" | "new" | an account id, as in the file import."""
    hit(db, [(40, ("upload", str(u.id)))])
    parsed = _from_device(body)
    if not parsed.rows:
        raise ApiError(422, "В выписке не нашлось операций")
    began = time.perf_counter()
    try:
        batch = imports.import_statement(db, u, parsed, source="pdf", target=body.accountId or "auto")
    except LookupError as e:
        logs.event("import_failed", reason="account_not_found", where="device")
        raise ApiError(404, str(e)) from None
    logs.event("import_done", bank=batch.bank, count=batch.parsed, skipped=batch.skipped, duplicates=batch.duplicates,
               review=batch.needs_review, duration_ms=round((time.perf_counter() - began) * 1000), where="device")
    try:
        research_share.sync(db, u)
    except Exception:  # sharing must never break an import
        db.rollback()
        logs.event("research_sync_failed")
    return report(batch, parsed.warnings, db, parsed.notes)


def _preview_of(parsed: ParsedStatement, db: Session, u: User, request: Request | None) -> ImportPreviewOut:
    def keep(status: int, reason: str, context: dict) -> None:
        if request is not None:
            _keep_failure(request, u, status, reason, context)

    if parsed.contracts:  # a debt certificate: no account and no operations, the person compares it with the loans
        issued = parsed.issued_on.isoformat()
        return ImportPreviewOut(bank=parsed.bank, accountName=parsed.account_name, currency="KZT", periodFrom=issued,
                                periodTo=issued, operations=0, needsChoice=False, accounts=[], warnings=parsed.warnings,
                                certificate=debt_certificate.preview(db, u, parsed))
    if not parsed.rows:
        keep(200, "в выписке не нашлось операций", {"bank": parsed.bank, "warnings": parsed.warnings[:20]})
    acc, how = imports.match_account(db, u, parsed)
    own = account_edit.accounts_of(db, u)
    dates = [r.booked_on for r in parsed.rows]
    return ImportPreviewOut(
        bank=parsed.bank, accountName=parsed.account_name, numberMask=parsed.account_mask,
        currency=imports.statement_currency(parsed),
        periodFrom=(parsed.period_from or (min(dates) if dates else None) or as_of(u)).isoformat(),
        periodTo=(parsed.period_to or (max(dates) if dates else None) or as_of(u)).isoformat(),
        operations=len(parsed.rows),
        openingBalance=None if parsed.opening_balance_minor is None else to_major(parsed.opening_balance_minor),
        closingBalance=None if parsed.closing_balance_minor is None else to_major(parsed.closing_balance_minor),
        suggestedAccountId=str(acc.id) if acc else None, matchedBy=how,
        needsChoice=how not in ("number", "saved"),
        accounts=[ImportAccountOption(id=str(a.id), bank=a.bank, name=a.name, currency=a.currency,
                                      numberMask=a.number_mask) for a in own],
        warnings=parsed.warnings)


@router.get("/imports/links", response_model=list[StatementLinkOut], dependencies=[Depends(gate("imports"))])
def list_statement_links(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The accounts the person chose by hand for a statement: later statements with the same card go there alone."""
    return statements.list_statement_links(db, u)


@router.patch("/imports/links/{link_id}", response_model=StatementLinkOut, dependencies=[Depends(gate("imports"))])
def change_statement_link(link_id: PathId, body: StatementLinkIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return statements.change_statement_link(db, u, link_id, body)


@router.delete("/imports/links/{link_id}", response_model=Ok, dependencies=[Depends(gate("imports"))])
def reset_statement_link(link_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Forget the answer: the next statement is matched by its number again, or asks."""
    return statements.reset_statement_link(db, u, link_id)


@router.get("/imports", response_model=list[ImportItemOut])
def list_imports(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's uploaded statements, newest first: one of them can be undone (a statement in the wrong account)."""
    return statements.list_imports(db, u)


@router.get("/imports/{import_id}/undo", response_model=ImportUndoOut)
def import_undo_preview(import_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What undoing this import would remove: shown before the person confirms."""
    return statements.import_undo_preview(db, u, import_id)


@router.delete("/imports/{import_id}", response_model=ImportUndoOut)
def undo_import(import_id: PathId, confirmCount: int | None = Query(default=None, ge=0, le=10**7),
                u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Undo an import as if the statement was never uploaded (services/import_undo.py, SoT-017). `confirmCount` must
    equal the number of its operations. Then the statement can be uploaded again to the right account."""
    return statements.undo_import(db, u, import_id, confirmCount)


@router.post("/imports", response_model=ImportReportOut, status_code=201, dependencies=[Depends(gate("imports"))])
async def import_statement(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """JSON {"bank": "..."} runs a synthetic demo statement through the real pipeline. multipart (fields `bank`,
    `file`, optional `accountId` = "auto" | "new" | an account id) is the real PDF path: the bank is detected from the
    PDF (Kaspi Gold and deposit, Kaspi Pay, Halyk, Freedom Bank, ForteBank card and deposit, Eurasian Bank, Bank CenterCredit
    and Otbasy Bank deposits); the account is the one the user confirmed in the preview."""
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/"):
        parsed, form = await _parse_upload(request, db, u)
        if parsed.contracts:
            raise ApiError(422, "Это справка о задолженности, а не выписка: проверьте остатки и подтвердите их")
        began = time.perf_counter()
        try:
            batch = imports.import_statement(db, u, parsed, source="pdf", target=str(form.get("accountId") or "auto"))
        except LookupError as e:
            logs.event("import_failed", reason="account_not_found")
            _keep_failure(request, u, 404, str(e), {"bank": parsed.bank})
            raise ApiError(404, str(e)) from None
        except Exception as e:  # not expected: keep the file, the error goes to the error log as before
            db.rollback()
            _keep_failure(request, u, 500, f"{type(e).__name__}: {e}", {"bank": parsed.bank, "rows": len(parsed.rows)})
            raise
        if not parsed.rows or batch.parsed == 0:
            _keep_failure(request, u, 201, "в выписке не нашлось операций", {"bank": parsed.bank, "warnings": parsed.warnings[:20]})
        logs.event("import_done", bank=batch.bank, count=batch.parsed, skipped=batch.skipped, duplicates=batch.duplicates,
                   review=batch.needs_review, duration_ms=round((time.perf_counter() - began) * 1000))
        try:
            research_share.sync(db, u)  # only for a person who agreed: the months that are complete now
        except Exception:  # sharing must never break an import
            db.rollback()
            logs.event("research_sync_failed")
        return report(batch, parsed.warnings, db, parsed.notes)
    if not demo_allowed():  # the JSON form generates made-up operations: never in production
        raise ApiError(404, "Не найдено")
    try:
        bank = ImportJsonIn.model_validate(await request.json()).bank
    except ValueError:
        raise ApiError(422, "Ожидается JSON {\"bank\": \"...\"} или multipart с файлом") from None
    today = as_of(u)
    parsed = synthetic.generate(bank, today - timedelta(days=SYNTHETIC_DAYS), today - timedelta(days=1))
    return report(imports.import_statement(db, u, parsed, source="synthetic"), db=db)
