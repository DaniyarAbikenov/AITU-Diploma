"""The chat's history, kept on the server so it follows the person to another device (ADR-0013).

Only the last KEEP turns are kept; the person can clear them at any time, and they go with the account. The model sees
the last CONTEXT turns of them, so a follow-up question («а на неделю?») makes sense."""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import ChatTurn, User

KEEP = 100
CONTEXT = 6


def recent(db: Session, u: User, n: int = KEEP) -> list[ChatTurn]:
    """The last n turns, oldest first."""
    rows = db.scalars(select(ChatTurn).where(ChatTurn.user_id == u.id).order_by(ChatTurn.id.desc()).limit(n)).all()
    return list(reversed(rows))


def add(db: Session, u: User, role: str, text: str, source: str | None = None, tools: list[str] | None = None,
        sources: list[str] | None = None) -> ChatTurn:
    t = ChatTurn(user_id=u.id, role=role, text=text[:2000], source=source, tools=tools or [], sources=sources or [])
    db.add(t)
    db.flush()
    old = db.scalars(select(ChatTurn.id).where(ChatTurn.user_id == u.id).order_by(ChatTurn.id.desc()).offset(KEEP)).all()
    if old:
        db.execute(delete(ChatTurn).where(ChatTurn.id.in_(old)))
    return t


def clear(db: Session, u: User) -> None:
    db.execute(delete(ChatTurn).where(ChatTurn.user_id == u.id))
