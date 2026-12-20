"""One row by its id, only for its owner. Somebody else's row answers exactly like a missing one (404)."""
from typing import TypeVar

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.models import User

Row = TypeVar("Row")


def owned(db: Session, u: User, model: type[Row], row_id: int | str | None, missing: str) -> Row:
    """`row_id` may be the text of a request; `missing` is what the person reads when there is no such row."""
    key = parse_id(row_id) if isinstance(row_id, str) else row_id
    row = db.get(model, key) if key else None
    if row is None or row.user_id != u.id:
        raise ApiError(404, missing)
    return row
