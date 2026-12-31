"""Statement import pipeline: accounts -> dedup -> categorization -> internal transfers -> recurring detection."""
import hashlib
import re
from collections import Counter, defaultdict
from datetime import date
from types import SimpleNamespace

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.catalog import SUBSCRIPTION_HINTS
from app.core.config import as_of as app_today
from app.domain.categorization import Categorized, categorize
from app.models import (
    Account,
    AccountCheckpoint,
    ImportBatch,
    IncomeLink,
    IncomeSource,
    MerchantRule,
    Obligation,
    ObligationLink,
    Transaction,
    User,
)
from app.parsers.base import ParsedStatement
from app.parsers.kaspi import is_deposit_move
from app.parsers.redact import mask_merchant
from app.services import fx, matching, merchant_hints, planned_match, statement_links
from app.services.accounts import add_checkpoint, guess_kind, latest_checkpoint


def fit(value: str | None, column) -> str | None:
    """Text from a statement cut to the length of its column. PostgreSQL rejects a longer value (SQLite keeps it), so
    one long description, such as a Freedom top-up with the sender's details, would fail the whole import."""
    limit = column.type.length
    if value is None or len(value) <= limit:
        return value
    return value[:limit - 1].rstrip() + "…"


def user_rules(db: Session, user: User) -> dict[str, str]:
    rows = db.scalars(select(MerchantRule).where(MerchantRule.user_id == user.id)).all()
    return {r.merchant: r.category_id for r in rows}


def match_account(db: Session, user: User, parsed: ParsedStatement) -> tuple[Account | None, str | None]:
    """The user's account this statement belongs to and how it was found: by the number from the header (reliable),
    by the header name (no number printed: needs the user's confirmation in the preview), or none. An answer the
    person gave earlier for this very statement ("saved") comes first and needs no confirmation."""
    saved = statement_links.account_for(db, user, fit(parsed.statement_key, Account.statement_key), parsed.currency)
    if saved is not None:
        return saved, "saved"
    # accounts in different currencies may share the last 4 digits
    same_currency = [Account.currency == parsed.currency] if parsed.currency else []
    key = fit(parsed.statement_key, Account.statement_key)
    acc = db.scalar(select(Account).where(Account.user_id == user.id, Account.statement_key == key, *same_currency))
    if acc is not None:
        return acc, "number" if parsed.account_mask else "name"
    if parsed.account_mask:
        acc = db.scalar(select(Account).where(Account.user_id == user.id, Account.bank == parsed.bank, *same_currency,
                                              Account.number_mask == parsed.account_mask))
        if acc is not None:
            return acc, "number"
    name_key = fit(f"{parsed.bank}|name:{parsed.account_name}", Account.statement_key)
    acc = db.scalar(select(Account).where(Account.user_id == user.id, Account.bank == parsed.bank, or_(
        Account.statement_key == name_key,
        and_(Account.statement_key.is_(None), Account.name == fit(parsed.account_name, Account.name)))))
    return (acc, "name") if acc is not None else (None, None)


def get_or_create_account(db: Session, user: User, parsed: ParsedStatement, target: str = "auto",
                          trace: dict | None = None) -> Account:
    """target: "auto" (match by number, then by name), "new" (always a new account) or an account id the user chose.
    The chosen or found account remembers the statement key, so renaming it later does not break the link.
    `trace` receives what was done to the account: {"created": True} or its key and mask before they changed."""
    acc = None
    if target not in ("auto", "new"):
        acc = db.get(Account, int(target)) if str(target).isdigit() else None
        if acc is None or acc.user_id != user.id:
            raise LookupError("Счёт не найден")
    elif target == "auto":
        acc, _ = match_account(db, user, parsed)
    if acc is None:
        acc = Account(user_id=user.id, bank=parsed.bank, name=fit(parsed.account_name, Account.name), currency=statement_currency(parsed),
                      balance_minor=parsed.closing_balance_minor or 0,
                      kind=parsed.account_kind or guess_kind(parsed.account_name),
                      confirmed=True)  # an imported account is the person's own: no separate confirmation step
        db.add(acc)
        db.flush()
        if trace is not None:
            trace["created"] = True
    else:
        _fix_misread_deposit(acc, parsed.account_name)
    if trace is not None and not trace.get("created"):
        trace.update(key=acc.statement_key, mask=acc.number_mask)
    # a number from the header upgrades a name-based key; a key never changes when the account is renamed
    if acc.statement_key is None or (parsed.account_mask and acc.number_mask is None):
        acc.statement_key = fit(parsed.statement_key, Account.statement_key)
    if parsed.account_mask and acc.number_mask is None:
        acc.number_mask = parsed.account_mask
    return acc


MISREAD_DEPOSIT_NAME = "Kaspi Gold"
# Before the parser knew the running-balance column of a Kaspi deposit statement, the balance after each operation
# was glued to its description: "Перевод: Перевод на карту на kaspi.kz 58 164,61 ₸", and the page footer to the
# last operation of the statement.
BALANCE_TAIL = re.compile(r" +(\d{1,3}(?: \d{3})*),(\d{2}) ₸$")
FOOTER_TAIL = ' АО "Kaspi Bank"'


def _fix_misread_deposit(acc: Account, statement_name: str) -> bool:
    """A Kaspi deposit statement was once read as "Kaspi Gold" (its details mention the card), so the deposit
    became a current account. Fixed only while the account keeps that name and type: a user's choice stays."""
    if acc.name == MISREAD_DEPOSIT_NAME and acc.kind == "current" and guess_kind(statement_name) == "deposit":
        acc.name, acc.kind = statement_name, "deposit"
        return True
    return False


def backfill_deposit_balances(db: Session) -> int:
    """Kaspi deposit statements imported before the fix: strip the glued balance from the descriptions (and
    recompute their dedup keys, so uploading the statement again adds no copies), make the account a deposit and
    give it its last printed balance when it has none. Idempotent."""
    rows = db.scalars(select(Transaction).join(Account, Account.id == Transaction.account_id).where(
        Account.bank == "Kaspi Bank", Transaction.source != "manual",
        or_(Transaction.merchant.endswith(" ₸"), Transaction.merchant.contains(FOOTER_TAIL))).order_by(Transaction.id)).all()
    last: dict[int, tuple[date, int]] = {}
    for t in rows:
        merchant = t.merchant.split(FOOTER_TAIL)[0]
        m = BALANCE_TAIL.search(merchant)
        if not m or merchant.partition(": ")[0] not in ("Пополнение", "Перевод", "Вознаграждение", "Снятие", "Платеж", "Разное"):
            continue
        t.merchant = merchant[:m.start()]
        balance = int(m.group(1).replace(" ", "")) * 100 + int(m.group(2))
        if t.account_id not in last or t.booked_on >= last[t.account_id][0]:  # rows are stored in statement order
            last[t.account_id] = (t.booked_on, balance)
    for account_id, (day, balance) in last.items():
        acc = db.get(Account, account_id)
        _fix_misread_deposit(acc, "Kaspi Депозит")
        seen: Counter = Counter()
        for t in db.scalars(select(Transaction).where(Transaction.account_id == acc.id, Transaction.source != "manual")
                            .order_by(Transaction.id)):
            base = (t.booked_on, t.amount_minor, t.merchant)
            row = SimpleNamespace(ref=None, booked_on=t.booked_on, amount_minor=t.amount_minor, merchant=t.merchant)
            t.dedup_key = dedup_key(acc.user_id, acc.id, row, seen[base])
            seen[base] += 1
        if latest_checkpoint(db, acc) is None:
            add_checkpoint(db, acc, balance, day, "statement")
    db.commit()
    return len(last)


def confirm_imported_accounts(db: Session) -> int:
    """Accounts imports created before imports confirmed them at once (2026-12-12) are confirmed now. An old import
    (no `account_before`) told that it created its account only by leaving it unconfirmed (`import_undo._created`):
    before the account is confirmed, such an import records it, so undoing it still takes the account away.
    Idempotent."""
    rows = db.scalars(select(Account).where(Account.confirmed.is_(False))).all()
    for a in rows:
        for b in db.scalars(select(ImportBatch).where(ImportBatch.account_id == a.id)):
            if b.account_before is None:  # a JSON null, not an SQL NULL: filtered here, not in the query
                b.account_before = {"legacy": True, "created": True}
        a.confirmed = True
    db.commit()
    return len(rows)


def backfill_statement_keys(db: Session) -> int:
    """Accounts created by imports before statement keys existed get a key from their current bank and name.
    Only the key is written; operations, balances and names stay as they are."""
    rows = db.scalars(select(Account).where(Account.statement_key.is_(None))).all()
    n = 0
    for a in rows:
        if db.scalar(select(ImportBatch.id).where(ImportBatch.user_id == a.user_id, ImportBatch.bank == a.bank).limit(1)):
            a.statement_key = f"{a.bank}|name:{a.name}"
            n += 1
    db.commit()
    return n


def statement_currency(parsed: ParsedStatement) -> str:
    """The account currency is the currency of most operations of the statement (KZT for an empty one)."""
    if parsed.currency:
        return parsed.currency if parsed.currency in fx.SUPPORTED else "KZT"
    counts = Counter(r.currency for r in parsed.rows)
    top = counts.most_common(1)[0][0] if counts else "KZT"
    return top if top in fx.SUPPORTED else "KZT"


def record_statement_checkpoint(db: Session, acc: Account, parsed: ParsedStatement, batch: ImportBatch | None = None) -> None:
    """The closing balance from the statement header becomes a dated checkpoint (FR-12), once per statement. The account
    balance follows the newest known balance, so an older statement only adds history."""
    end = parsed.period_to or max((r.booked_on for r in parsed.rows), default=None)
    if parsed.closing_balance_minor is None or end is None:
        return
    exists = db.scalar(select(AccountCheckpoint.id).where(
        AccountCheckpoint.account_id == acc.id, AccountCheckpoint.as_of == end, AccountCheckpoint.source == "statement",
        AccountCheckpoint.balance_minor == parsed.closing_balance_minor))
    if exists:
        return
    # A balance stored before checkpoints existed came from a newer statement: an older one must not take its place.
    if latest_checkpoint(db, acc) is None and acc.balance_minor and _older_than_known(db, acc, end):
        return
    cp = add_checkpoint(db, acc, parsed.closing_balance_minor, end, "statement")
    if batch is not None:
        cp.batch_id = batch.id


def user_kind_rules(db: Session, user: User) -> dict[str, str]:
    rows = db.scalars(select(MerchantRule).where(MerchantRule.user_id == user.id, MerchantRule.kind.is_not(None))).all()
    return {r.merchant: r.kind for r in rows}


def _older_than_known(db: Session, acc: Account, end: date) -> bool:
    """True when the account already has imported operations after the end of this statement."""
    last = db.scalar(select(func.max(Transaction.booked_on)).where(Transaction.account_id == acc.id,
                                                                  Transaction.source != "manual"))
    return last is not None and end < last


def _stored_masked(db: Session, user: User, acc: Account, parsed: ParsedStatement) -> tuple[Counter, set]:
    """What the account already holds in the dates of this statement, by (date, amount, masked text), and the keys where
    a stored text changes when masked. A statement loaded once with names and once without them (on the device, or with
    «hide names») must still be recognised as the same one; rows read the same way are found by their own key."""
    dates = [r.booked_on for r in parsed.rows if isinstance(r.booked_on, date) and not r.ref]
    if not dates:
        return Counter(), set()
    rows = db.execute(select(Transaction.booked_on, Transaction.amount_minor, Transaction.merchant).where(
        Transaction.user_id == user.id, Transaction.account_id == acc.id, Transaction.booked_on >= min(dates),
        Transaction.booked_on <= max(dates), Transaction.dedup_key.not_like("manual-%"))).all()
    counts: Counter = Counter()
    affected: set = set()
    for d, amount, merchant in rows:
        masked = mask_merchant(merchant)
        counts[(d, amount, masked)] += 1
        if masked != merchant:
            affected.add((d, amount, masked))
    return counts, affected


def dedup_key(user_id: int, account_id: int, row, seq: int) -> str:
    what = f"ref:{row.ref}" if row.ref else row.merchant
    raw = f"{user_id}|{account_id}|{row.booked_on}|{row.amount_minor}|{what}|{seq}"
    return hashlib.sha1(raw.encode()).hexdigest()


def backfill_deposit_moves(db: Session) -> int:
    """Deposit statements imported before the parser knew these rows: moves between own accounts were counted as
    spending and income. A type the user set by hand wins. Idempotent."""
    rows = db.scalars(select(Transaction).join(Account, Account.id == Transaction.account_id).where(
        Account.bank == "Kaspi Bank", Transaction.internal.is_(False), Transaction.user_kind.is_(None),
        or_(*(Transaction.merchant.startswith(f"{op}:") for op in ("Перевод", "Пополнение"))))).all()
    fixed = 0
    for t in rows:
        op, _, details = t.merchant.partition(": ")
        if not is_deposit_move(op, details) or (t.amount_minor < 0) != (op == "Перевод"):
            continue
        t.internal, t.needs_review = True, False
        if t.category_source != "user":
            t.category_id = "transfers"
        fixed += 1
    db.commit()
    return fixed


MAX_AMOUNT_MINOR = 10**14  # 1 trillion: the bound of every amount the user can type
MAX_WARNINGS = 50


def row_problem(row, today: date) -> str | None:
    """Why a parsed row cannot be imported, or None when it can."""
    if not isinstance(row.booked_on, date) or row.booked_on.year < 2000 or (row.booked_on - today).days > 31:
        return "дата не распознана или вне допустимого периода"
    if not isinstance(row.amount_minor, int) or isinstance(row.amount_minor, bool):
        return "сумма не распознана"
    if row.amount_minor == 0:
        return "нулевая сумма"
    if abs(row.amount_minor) > MAX_AMOUNT_MINOR:
        return "сумма вне допустимых границ"
    if not (isinstance(row.currency, str) and len(row.currency) == 3 and row.currency.isalpha()):
        return "не распознана валюта"
    return None


def review_reason(cat: Categorized) -> str | None:
    if not cat.needs_review:
        return None
    return f"ambiguous:{','.join(cat.candidates)}" if cat.reason == "ambiguous" else (cat.reason or "unknown")


def import_statement(db: Session, user: User, parsed: ParsedStatement, source: str = "synthetic",
                     target: str = "auto") -> ImportBatch:
    """Idempotent: re-importing the same statement adds no rows (dedup on date, amount, document number or
    merchant, occurrence #)."""
    trace: dict = {}
    explicit = target not in ("auto", "new")
    found = match_account(db, user, parsed)[0] if explicit else None  # what the program alone would have chosen
    acc = get_or_create_account(db, user, parsed, target, trace)
    if not trace.get("created") and (trace.get("key"), trace.get("mask")) == (acc.statement_key, acc.number_mask):
        trace = {}  # the account is as it was ({} and not NULL: NULL marks an import made before this was recorded)
    batch = ImportBatch(user_id=user.id, bank=parsed.bank, source=source, status="done", account_id=acc.id,
                        account_before=trace)
    db.add(batch)
    db.flush()
    link_key = fit(parsed.statement_key, Account.statement_key)
    if explicit and (found is None or found.id != acc.id):
        statement_links.remember(db, user, link_key, parsed.currency, acc, batch.id)  # the next statement goes here alone
    elif target == "new":
        statement_links.forget(db, user, link_key, parsed.currency)  # "this is a new card": the old answer is out of date
    rules = user_rules(db, user)
    kind_rules = user_kind_rules(db, user)
    seen: Counter = Counter()
    added = review = skipped = duplicates = 0
    dates = []
    # a fixed demo date (APP_AS_OF) must not turn the real days of a statement into "future"
    today = max(app_today(user), date.today())
    decided = merchant_hints.all_admin_rules(db)
    known: dict[str, bool] = {}
    stored_counts, stored_affected = _stored_masked(db, user, acc, parsed)
    seen_masked: Counter = Counter()
    for n, row in enumerate(parsed.rows, 1):
        problem = row_problem(row, today)
        if problem:
            # one bad row does not stop the statement: it is left out and named in the report
            skipped += 1
            when = row.booked_on.isoformat() if isinstance(row.booked_on, date) else "без даты"
            parsed.warnings.append(f"Строка {n} ({when}): {problem}, строка пропущена")
            continue
        base = (row.booked_on, row.amount_minor, row.ref or row.merchant)
        seq = seen[base]
        seen[base] += 1
        key = dedup_key(user.id, acc.id, row, seq)
        dates.append(row.booked_on)
        if db.scalar(select(Transaction.id).where(Transaction.user_id == user.id, Transaction.dedup_key == key)):
            duplicates += 1
            continue
        if not row.ref and stored_counts:
            masked = mask_merchant(row.merchant)
            mk = (row.booked_on, row.amount_minor, masked)
            if masked != row.merchant or mk in stored_affected:
                seen_masked[mk] += 1
                if seen_masked[mk] <= stored_counts.get(mk, 0):
                    duplicates += 1
                    continue
        merchant = fit(row.merchant or "Без описания", Transaction.merchant)
        cat = categorize(merchant, rules)
        if cat.layer == "dictionary" and (k := merchant_hints.key(merchant)) is not None:
            if k not in known:  # the shared registry (people's votes, the seed) is above the word list: its hint is shown in the queue
                known[k] = merchant_hints.known(db, k)
            if known[k]:
                cat = Categorized("other", "none", True, "unknown")
        if cat.source != "user" and decided and (k := merchant_hints.key(merchant)) in decided:
            cat = Categorized(decided[k], "model", False)  # the administrator's default beats the dictionary
        elif row.category and cat.source != "user":
            cat = Categorized(row.category, "model", False)
        db.add(Transaction(user_id=user.id, account_id=acc.id, batch_id=batch.id, booked_on=row.booked_on,
                           amount_minor=row.amount_minor, currency=row.currency, merchant=merchant,
                           category_id=cat.category_id, category_source=cat.source, needs_review=cat.needs_review,
                           review_reason=review_reason(cat),
                           internal=row.internal, user_kind=kind_rules.get(merchant),
                           deal_ref=fit(row.deal, Transaction.deal_ref), dedup_key=key))
        added += 1
        review += cat.needs_review
    batch.parsed, batch.needs_review, batch.skipped, batch.duplicates = added, review, skipped, duplicates
    batch.warnings = parsed.warnings[:MAX_WARNINGS] or None
    if parsed.period_from and parsed.period_to:
        batch.period_from, batch.period_to = parsed.period_from, parsed.period_to
    elif dates:
        batch.period_from, batch.period_to = min(dates), max(dates)
    record_statement_checkpoint(db, acc, parsed, batch)
    db.flush()
    link_conversions(db, user)
    mark_internal_transfers(db, user)
    planned_match.auto_settle(db, user, batch.id)  # the operation that is a planned item: not counted twice
    matching.sync(db, user)
    detect_recurring(db, user)
    if parsed.regular_topup:
        from app.services import regular_topup

        regular_topup.propose_payment(db, user, acc)
    db.commit()
    return batch


def transfer_candidates(db: Session, user: User) -> list[tuple[Transaction, list[Transaction]]]:
    """For every outgoing operation not yet a transfer: incoming operations on another own account with the same
    amount and currency within +-1 day."""
    txs = db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.transfer_group.is_(None),
                                               Transaction.user_kind.is_(None), Transaction.voided.is_(False),
                                               Transaction.account_id.is_not(None),
                                               Transaction.category_id.in_(("transfers", "savings")))).all()
    outs = [t for t in txs if t.amount_minor < 0 and not t.internal]
    # a deposit statement marks its top-ups as own money already (Otbasy, Forte, BCC): such a top-up is still the twin
    # of the card's outgoing transfer, which is not spending either
    ins = [t for t in txs if t.amount_minor > 0]
    out = []
    for o in outs:
        match = [i for i in ins if i.account_id != o.account_id and i.amount_minor == -o.amount_minor
                 and i.currency == o.currency and abs((i.booked_on - o.booked_on).days) <= 1]
        if match:
            out.append((o, match))
    return out


def mark_internal_transfers(db: Session, user: User) -> int:
    """Link a pair automatically only when it is unambiguous: the outgoing operation has exactly one incoming twin
    and that twin matches no other outgoing operation. Ambiguous pairs wait for the user (GET /transfers/candidates)."""
    pairs = transfer_candidates(db, user)
    twins_of: Counter = Counter(i.id for _, ins in pairs for i in ins)
    marked = 0
    for o, ins in pairs:
        if len(ins) == 1 and twins_of[ins[0].id] == 1:
            i = ins[0]
            group = f"auto-{o.id}-{i.id}"
            o.internal = i.internal = True
            o.needs_review = i.needs_review = False
            o.transfer_group = i.transfer_group = group
            marked += 2
    return marked


def _rate_fits(o: Transaction, i: Transaction) -> bool:
    """The tenge leg is the currency leg times the rate of the deal id (1% for rounding and fees)."""
    try:
        rate = float(o.deal_ref.rsplit("@", 1)[1])
    except (IndexError, ValueError):
        return False
    kzt, cur = (o, i) if o.currency == "KZT" else (i, o)
    expected = abs(cur.amount_minor) * rate
    return kzt.currency == "KZT" and abs(abs(kzt.amount_minor) - expected) <= max(0.01 * expected, 100)


def link_conversions(db: Session, user: User) -> int:
    """Both legs of a currency conversion carry the same deal id, and one request may be executed in several parts:
    a part out is linked to a part in when the amounts fit the rate one to one. The legs are on different accounts;
    the statements may be loaded in any order."""
    deals: dict[str, list[Transaction]] = defaultdict(list)
    for t in db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.deal_ref.is_not(None),
                                                  Transaction.account_id.is_not(None), Transaction.transfer_group.is_(None), Transaction.voided.is_(False))):
        deals[t.deal_ref].append(t)
    linked = 0
    for legs in deals.values():
        outs, ins = [t for t in legs if t.amount_minor < 0], [t for t in legs if t.amount_minor > 0]
        fits = {o.id: [i for i in ins if i.account_id != o.account_id and i.currency != o.currency and _rate_fits(o, i)]
                for o in outs}
        taken = Counter(i.id for match in fits.values() for i in match)
        for o in outs:
            match = fits[o.id]
            if len(match) == 1 and taken[match[0].id] == 1:
                o.transfer_group = match[0].transfer_group = f"auto-{o.id}-{match[0].id}"
                linked += 2
    return linked


def _kind(name: str, category: str) -> str:
    low = name.lower()
    if category == "housing":
        return "rent" if "аренда" in low else "utility"
    if category == "credit":
        return "installment" if "рассрочка" in low else "credit"
    return "subscription"


def detect_recurring(db: Session, user: User) -> tuple[int, int]:
    """Find monthly obligations and incomes: same merchant in >= 3 distinct months, similar amount and day."""
    txs = db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.internal.is_(False))).all()
    groups: dict[tuple[str, bool], list[Transaction]] = defaultdict(list)
    for t in txs:
        groups[(t.merchant, t.amount_minor > 0, t.currency or "KZT")].append(t)
    obligations = db.scalars(select(Obligation).where(Obligation.user_id == user.id)).all()
    incomes = db.scalars(select(IncomeSource).where(IncomeSource.user_id == user.id)).all()
    existing_ob = {o.name for o in obligations}  # rejected ones too: a "not mine" is never proposed again
    existing_in = {i.name for i in incomes}
    # operations the user already tied to a payment or an income: their merchant is in the plan under another name
    tied = set(db.scalars(select(ObligationLink.transaction_id).join(Obligation, Obligation.id == ObligationLink.obligation_id)
                          .where(Obligation.user_id == user.id, ObligationLink.rejected.is_(False))))
    tied |= set(db.scalars(select(IncomeLink.transaction_id).where(IncomeLink.user_id == user.id)))
    masks = [r.pattern_key for r in matching.active_rules(db, user)]
    new_ob = new_in = 0
    newest = max((t.booked_on for t in txs), default=None)
    for (merchant, is_income, currency), items in groups.items():
        if currency != "KZT" and fx.factor(db, currency) is None:
            continue  # a plan item in a currency without a rate is never created (SoT-008)
        min_months = 3
        if not is_income and items[0].category_id == "credit":
            # Loan payments change when a loan is replaced or topped up: take the amount cluster (+-3%) that repeats
            # in the most months, accept two months for it, but only while it is still being paid (last 45 days).
            best = _best_cluster(items)
            if newest and (newest - max(t.booked_on for t in best)).days <= 45:
                items, min_months = best, 2
        months = {(t.booked_on.year, t.booked_on.month) for t in items}
        if len(months) < min_months:
            continue
        amounts = sorted(abs(t.amount_minor) for t in items)
        median = amounts[len(amounts) // 2]
        if any(abs(a - median) > 0.05 * median for a in amounts):
            continue
        days = sorted(t.booked_on.day for t in items)
        if days[-1] - days[0] > 3:
            continue
        day = days[len(days) // 2]
        category = items[0].category_id
        if any(t.id in tied for t in items) or _same_as_planned(obligations if not is_income else incomes, median, day,
                                                                 currency):
            continue
        if is_income:
            if category == "income" and merchant not in existing_in:
                db.add(IncomeSource(user_id=user.id, name=merchant, amount_minor=median, day_of_month=day, detected=True,
                                    currency=currency))
                new_in += 1
            continue
        is_sub = any(h in merchant.lower() for h in SUBSCRIPTION_HINTS)
        if category in ("housing", "credit") or is_sub:
            # a payment the user already has under another name is not proposed again
            covered = any(matching.matches(k, matching.normalize(merchant)) for k in masks)
            if merchant not in existing_ob and not covered:
                ends = _installment_end(merchant)
                db.add(Obligation(user_id=user.id, name=merchant, kind=_kind(merchant, "other" if is_sub else category),
                                  amount_minor=median, day_of_month=day, ends_at=ends, detected=True, currency=currency))
                new_ob += 1
    return new_ob, new_in


def _same_as_planned(items, amount_minor: int, day: int, currency: str = "KZT") -> bool:
    """A payment or an income the plan already has under another name: the same currency, about the same amount (5 %)
    about the same day (3 days). Rejected items do not count: they say what the user does not pay, not what the plan
    holds."""
    return any(not getattr(x, "rejected", False) and (x.currency or "KZT") == currency
               and abs(x.amount_minor - amount_minor) <= 0.05 * max(x.amount_minor, 1)
               and abs(x.day_of_month - day) <= 3 for x in items)


def _best_cluster(items: list[Transaction]) -> list[Transaction]:
    def near(seed: Transaction) -> list[Transaction]:
        return [t for t in items if abs(abs(t.amount_minor) - abs(seed.amount_minor)) <= 0.03 * abs(seed.amount_minor)]

    return max((near(t) for t in items),
               key=lambda c: (len({(t.booked_on.year, t.booked_on.month) for t in c}), max(t.booked_on for t in c)))


def _installment_end(merchant: str) -> str | None:
    """End dates are unknown from a statement alone; demo merchants carry known terms (user confirms in onboarding)."""
    known = {"Kaspi Рассрочка — iPhone": "2027-04", "Halyk Кредит наличными": "2028-02"}
    return known.get(merchant)

