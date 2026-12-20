"""What regular payments, incomes and goals of the plan share: ownership, the season, the months they run, confirm and reject."""
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_major
from app.models import (
    Transaction,
    User,
)
from app.schemas import (
    MatchPreviewItem,
)
from app.services.accounts import tx_amount, tx_date

SEASONAL_KINDS = ("rent", "subscription", "utility", "tax", "education", "alimony")


def monthly_amounts(item, month: str, amount) -> dict[str, int | float]:
    """The entered amount of each of the 24 months from `month` of an item that varies; 0 where it has no money."""
    start = int(month[:4]) * 12 + int(month[5:7]) - 1
    keys = (f"{y}-{m + 1:02d}" for y, m in (divmod(start + k, 12) for k in range(24)))
    return {k: to_major(amount(k)) if item.pays_in(k) else 0 for k in keys}


def checked_season(kind: str | None, season: list[float] | None) -> list[float] | None:
    """A profile as stored: None for "the same every month". `kind` is None for an income."""
    if season is None or all(abs(x - 1) < 1e-9 for x in season):
        return None
    if kind is not None and kind not in SEASONAL_KINDS:
        raise ApiError(422, "У этого платежа фиксированный график: сумма по сезону не задаётся")
    if not any(season):
        raise ApiError(422, "Хотя бы в одном месяце сумма должна быть больше нуля")
    return [round(x, 6) for x in season]


def apply_decision(row, body) -> None:
    """Confirm and reject are exclusive: confirming clears a rejection and the other way round."""
    if body.rejected:
        row.rejected, row.confirmed = True, False
    elif body.confirmed:
        row.confirmed, row.rejected = True, False
    else:
        if body.confirmed is False:
            row.confirmed = False
        if body.rejected is False:
            row.rejected = False


def check_months(starts: str | None, ends: str | None, words: str = "Последний месяц платежа раньше первого") -> None:
    if starts and ends and ends < starts:
        raise ApiError(422, words)


def own(db: Session, model, item_id: int, user: User, what: str):
    row = db.get(model, item_id)
    if not row or row.user_id != user.id:
        raise ApiError(404, f"{what} не найден(а)")
    return row

PREVIEW_ITEMS = 50


def preview_item(t: Transaction, taken: dict[int, str], mine: frozenset[int] = frozenset()) -> MatchPreviewItem:
    return MatchPreviewItem(transactionId=str(t.id), date=tx_date(t).isoformat(), amount=to_major(tx_amount(t)),
                            currency=t.currency, merchant=t.merchant, linkedTo=taken.get(t.id), linked=t.id in mine)
