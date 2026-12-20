"""The password asked again before a risky step. Attempts are limited per person and address."""
from fastapi import Request
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.ratelimit import clear, client_ip, hit
from app.core.security import verify_password
from app.models import User


def confirm_password(db: Session, u: User, password: str, request: Request) -> None:
    hit(db, [(5, ("confirm", str(u.id), client_ip(request)))])
    if not verify_password(password, u.password_hash):
        raise ApiError(422, "Неверный текущий пароль")
    clear(db, "confirm", str(u.id), client_ip(request))
