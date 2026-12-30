"""Sign-in and the profile."""
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.passwords import MAX_LEN
from app.schemas.common import InModel


class RegisterIn(InModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(max_length=MAX_LEN)
    name: str = Field(min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    consent: bool = False  # consent to personal data processing; registration is refused without it
    cameFrom: str | None = Field(default=None, max_length=200)  # the label of the link (core/came_from.py)
    role: Literal["user"] = "user"  # other roles are given only by an administrator


class TokenIn(InModel):
    token: str = Field(min_length=20, max_length=100)


class EmailIn(InModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)


class CodeIn(InModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ForgotIn(InModel):
    email: str = Field(max_length=254)


class ResetIn(TokenIn):
    password: str = Field(max_length=MAX_LEN)


class LoginIn(InModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=MAX_LEN)


class PasswordIn(InModel):
    password: str = Field(max_length=MAX_LEN)


class PasswordChangeIn(InModel):
    current: str = Field(max_length=MAX_LEN)
    new: str = Field(max_length=MAX_LEN)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    city: str
    currency: Literal["KZT"] = "KZT"
    timezone: str = "Asia/Almaty"
    tourDone: bool = False  # the guided tour was finished or skipped
    pinnedToday: str | None = None  # fixed date of the demo account (or of tests); null = the real date
    # null = not provided yet; the UI asks for it instead of showing zero
    plannedIncome: int | float | None = None
    essentialExpenses: int | float | None = None
    workHours: int | None = None
    dependents: int | None = None  # people the user supports
    indexPayments: bool = False
    indexIncome: bool = False
    role: str = "user"
    mustChangePassword: bool = False
    consentAt: str | None = None
    consentVersion: str | None = None
    phone: str | None = None
    language: str = "ru"
    avatar: str | None = None  # data URL of a small image, null = initials
    emailVerified: bool = False  # the address was proved by a letter
    # category choices help other people as anonymous hints (services/merchant_hints.py)
    shareCategoryVotes: bool = False


class SessionOut(BaseModel):
    id: str
    device: str | None = None
    createdAt: str
    expiresAt: str
    current: bool = False


class AuthOut(BaseModel):
    """The session itself is in the httpOnly cookie; token stays null (it was the Bearer token before the cookie)."""
    token: str | None = None
    csrf: str
    user: UserOut
    onboarded: bool
    impersonating: bool = False  # an administrator works in this account (POST /admin/users/{id}/impersonate)


class CsrfOut(BaseModel):
    csrf: str


class ProfilePatch(InModel):
    """Only the fields sent are changed. Sending null for a plan field marks it as unknown again."""
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, max_length=40)
    plannedIncome: float | None = Field(default=None, ge=0, le=1e12)
    essentialExpenses: float | None = Field(default=None, ge=0, le=1e12)
    workHours: int | None = Field(default=None, ge=1, le=744)
    dependents: int | None = Field(default=None, ge=0, le=20)
    indexPayments: bool | None = None  # forecast: payments (not loans) grow by official inflation; off by default
    indexIncome: bool | None = None
    tourDone: Literal[True] | None = None  # only ever set: replaying the tour changes nothing on the server
    phone: str | None = Field(default=None, max_length=32)
    language: Literal["ru", "kk", "en"] | None = None
    avatar: str | None = Field(default=None, max_length=200_000)  # "" or null removes it
    shareCategoryVotes: bool | None = None


class DataFileIn(BaseModel):
    """A file made by GET /me/export. Not an InModel: the file holds long texts (the photo) and many rows; the service
    checks the format, the tables and every value (services/profile.load_export), and the body has its own size limit."""
    format: str
    exportedAt: str | None = None
    tables: dict[str, list[dict[str, Any]]]


class DataFileOut(BaseModel):
    """What a file carries (preview) or carried (load), in rows. `skipped` = rows that pointed at rows not in the file."""
    accounts: int
    transactions: int
    payments: int
    goals: int
    other: int
    skipped: int
