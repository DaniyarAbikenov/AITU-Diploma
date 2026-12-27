"""Personal access tokens for the MCP server (ADR-0013): made by the person on a consent screen, shown once, kept as a
hash, limited to the tools they ticked, with an end date, and revocable at any time. The token is not a session: it
opens nothing but /api/v1/mcp."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import demo_account_off
from app.core.errors import ApiError
from app.models import McpCall, McpToken, User
from app.services import assistant_tools

PREFIX = "mcp_"
MAX_ACTIVE = 5
KEEP_CALLS = 500
DAYS = (30, 90, 365)

# what each tool shows a person on the consent screen, in their words
TITLES = {
    "get_spending_limit": "Сколько можно тратить в день и до какой даты",
    "get_shortfall_risk": "Шанс уйти в минус за 90 дней и самый низкий остаток",
    "get_month_spending": "Траты с начала месяца: всего и три крупные категории",
    "get_reserve": "На сколько дней хватит накоплений",
    "get_saving_suggestion": "Категория, где можно сэкономить, и лимит на неделю",
    "search_knowledge": "Объяснения приложения (общие тексты, без ваших данных)",
    "get_operations": "Операции: дата, сумма, категория и тип, последние 90 дней",
    "get_operations_with_merchants": "Операции с названиями продавцов (для отладки сервиса)",
}


def scopes() -> list[str]:
    return [*assistant_tools.TOOLS, *assistant_tools.PUBLIC, *assistant_tools.OPERATIONS]


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(x: datetime) -> datetime:
    return x if x.tzinfo else x.replace(tzinfo=timezone.utc)


def active(db: Session, u: User) -> list[McpToken]:
    rows = db.scalars(select(McpToken).where(McpToken.user_id == u.id, McpToken.revoked_at.is_(None))
                      .order_by(McpToken.id.desc())).all()
    return [t for t in rows if _aware(t.expires_at) > _now()]


def create(db: Session, u: User, name: str, chosen: list[str], days: int) -> tuple[McpToken, str]:
    if days not in DAYS:
        raise ApiError(422, "Срок токена: 30, 90 или 365 дней")
    chosen = [s for s in scopes() if s in set(chosen)]  # known ones only, once each, in one order
    if not chosen:
        raise ApiError(422, "Выберите хотя бы одно, что можно показывать")
    if len(active(db, u)) >= MAX_ACTIVE:
        raise ApiError(409, f"Не больше {MAX_ACTIVE} действующих токенов: отзовите ненужный")
    raw = PREFIX + secrets.token_urlsafe(32)
    t = McpToken(user_id=u.id, name=name.strip()[:40] or "Клиент", token_hash=_hash(raw), prefix=raw[:8], scopes=chosen,
                 expires_at=_now() + timedelta(days=days))
    db.add(t)
    db.flush()
    return t, raw


def revoke(db: Session, u: User, token_id: int) -> None:
    t = db.get(McpToken, token_id)
    if t is None or t.user_id != u.id:  # another person's token reads as unknown
        raise ApiError(404, "Токен не найден")
    t.revoked_at = t.revoked_at or _now()


def authenticate(db: Session, raw: str) -> tuple[McpToken, User] | None:
    """The token and its owner when the token is whole, not revoked and not expired, and the owner may use it."""
    if not raw.startswith(PREFIX):
        return None
    t = db.scalar(select(McpToken).where(McpToken.token_hash == _hash(raw)))
    if t is None or t.revoked_at is not None or _aware(t.expires_at) <= _now():
        return None
    u = db.get(User, t.user_id)
    if u is None or not u.is_active or demo_account_off(u.email) or u.role not in ("user", "admin"):
        return None
    t.last_used_at = _now()
    return t, u


def journal(db: Session, t: McpToken, method: str, tool: str | None, ok: bool) -> None:
    db.add(McpCall(user_id=t.user_id, token_id=t.id, method=method, tool=tool, ok=ok))
    db.flush()
    n = db.scalar(select(func.count()).select_from(McpCall).where(McpCall.user_id == t.user_id)) or 0
    if n > KEEP_CALLS:
        old = db.scalars(select(McpCall.id).where(McpCall.user_id == t.user_id).order_by(McpCall.id.desc())
                         .offset(KEEP_CALLS)).all()
        db.execute(delete(McpCall).where(McpCall.id.in_(old)))


def recent_calls(db: Session, u: User) -> list[tuple[McpCall, str]]:
    """The last fifty calls, newest first, each with the name of its token."""
    names = {t.id: t.name for t in db.scalars(select(McpToken).where(McpToken.user_id == u.id))}
    rows = db.scalars(select(McpCall).where(McpCall.user_id == u.id).order_by(McpCall.id.desc()).limit(50)).all()
    return [(c, names.get(c.token_id, "")) for c in rows]
