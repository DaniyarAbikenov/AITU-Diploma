import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import logs, passwords
from app.core.config import RESERVED_EMAILS, demo_account_off, pinned_today, settings
from app.core.db import Base, get_db
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.core.ratelimit import clear, client_ip, hit
from app.core.security import (
    BACK_COOKIE,
    DUMMY_HASH,
    SESSION_COOKIE,
    _aware,
    check_origin,
    csrf_for,
    current_session,
    current_user,
    device_label,
    hash_password,
    queue_cookie,
    revoke_sessions,
    session_of,
    sign_in,
    verify_password,
)
from app.insights.snapshot import Snapshot
from app.models import (
    Account,
    AccountCheckpoint,
    AccountShare,
    AllocationRule,
    AmountOverride,
    AmountRule,
    Asset,
    AssistantEvent,
    AssistantMessage,
    AuditLog,
    AuthSession,
    Category,
    CategoryPref,
    Challenge,
    DailyNeed,
    EmailOutbox,
    ForecastRun,
    Goal,
    GoalContribution,
    ImportBatch,
    IncomeAllocation,
    IncomeLink,
    IncomeSource,
    InsightDismissal,
    InsightState,
    MerchantAlias,
    MerchantHintDismissal,
    MerchantRule,
    MerchantSub,
    MerchantVote,
    Obligation,
    ObligationAmount,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PlannedPayment,
    PlannedSettlement,
    ProgressAward,
    PushSubscription,
    ResilienceSnapshot,
    SavedScenario,
    SavingsMask,
    SavingsSkip,
    SpendGroup,
    SpendTarget,
    StatementLink,
    StoryView,
    SubcategoryAnswer,
    SubcategorySkip,
    SubscriptionDecision,
    Transaction,
    TransactionEdit,
    TransferRequest,
    TxSub,
    User,
    UserSubcategory,
)
from app.schemas import (
    AuthOut,
    CsrfOut,
    LoginIn,
    Ok,
    PasswordChangeIn,
    PasswordIn,
    ProfilePatch,
    RegisterIn,
    SessionOut,
    UserOut,
)
from app.services import basis, features, merchant_hints

router = APIRouter(tags=["auth"])
CONSENT_VERSION = "2026-12-08-ga"  # version of the consent text shown at sign-up (frontend/src/i18n/legal.ts)


def _major(minor: int | None):
    return None if minor is None else to_major(minor)


def user_out(db: Session, u: User) -> UserOut:
    """Plan fields are the effective values: automatic ones when they can be computed, see services/basis.py."""
    snap = Snapshot(db, u)
    return UserOut(id=str(u.id), email=u.email, name=u.name, city=u.city, timezone=u.timezone or "Asia/Almaty",
                   pinnedToday=p.isoformat() if (p := pinned_today(u)) else None,
                   plannedIncome=_major(basis.income(snap)["valueMinor"]), essentialExpenses=_major(snap.essential_minor),
                   workHours=u.work_hours_month, dependents=u.dependents, indexPayments=bool(u.index_payments), indexIncome=bool(u.index_income), role=u.role, mustChangePassword=bool(u.must_change_password),
                   consentAt=u.consent_at.isoformat() if u.consent_at else None, consentVersion=u.consent_version,
                   tourDone=u.tour_seen_at is not None, shareCategoryVotes=bool(u.share_category_votes),
                   phone=u.phone, language=u.language or "ru", avatar=u.avatar)


def onboarded(db: Session, u: User) -> bool:
    return db.scalar(select(Transaction.id).where(Transaction.user_id == u.id).limit(1)) is not None


@router.post("/auth/register", response_model=AuthOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    check_origin(request)
    features.check_registration(db)
    email = body.email.strip().lower()
    hit(db, [(10, ("register-ip", client_ip(request)))])
    if settings.require_consent and not body.consent:
        raise ApiError(422, "Нужно согласие на обработку персональных данных")
    if why := passwords.problem_with(body.password, email):
        raise ApiError(422, why)
    digest = hash_password(body.password)  # always, so an existing address is not answered faster
    if db.scalar(select(User.id).where(User.email == email)) or (settings.production and email in RESERVED_EMAILS):
        raise ApiError(409, "Не удалось создать аккаунт с этими данными. Если он у вас уже есть, войдите.")
    u = User(email=email, name=body.name.strip(), city=body.city or "Алматы", password_hash=digest,
             role=body.role, consent_at=datetime.now(timezone.utc) if body.consent else None,
             consent_version=CONSENT_VERSION if body.consent else None)
    db.add(u)
    db.commit()
    request.state.actor = {"id": u.id, "role": u.role}
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=user_out(db, u), onboarded=False)


@router.post("/auth/login", response_model=AuthOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    check_origin(request)
    email, ip = body.email.strip().lower(), client_ip(request)
    hit(db, [(5, ("login", email, ip)), (50, ("login-account", email)), (60, ("login-ip", ip))])
    u = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, u.password_hash if u else DUMMY_HASH)
    if not u or not ok or not u.is_active or demo_account_off(u.email):
        if u:
            db.add(AuditLog(actor_id=None, actor_role="anonymous", action="login_failed", subject_id=u.id))
            db.commit()
        logs.event("login_failed", reason="inactive" if u and ok else "bad_credentials" if u else "unknown_email")
        raise ApiError(401, "Неверный email или пароль")
    clear(db, "login", email, ip)
    request.state.actor = {"id": u.id, "role": u.role}
    logs.user_id.set(u.id)
    logs.event("login", actor_role=u.role)
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=user_out(db, u), onboarded=onboarded(db, u))


@router.post("/auth/logout", response_model=Ok)
def logout(request: Request, s: AuthSession = Depends(current_session), db: Session = Depends(get_db)):
    revoke_sessions(db, s.user_id, only=s.id)
    db.commit()
    queue_cookie(request, SESSION_COOKIE)
    return Ok()


@router.get("/auth/session", response_model=AuthOut)
def this_session(s: AuthSession = Depends(current_session), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Who is signed in by the cookie, for a page opened after the sign-in (a new tab, the installed app started again):
    the page never sees the cookie itself."""
    return AuthOut(csrf=csrf_for(s.id), user=user_out(db, u), onboarded=onboarded(db, u), impersonating=bool(s.impersonator_id))


@router.post("/auth/cookie", response_model=CsrfOut)
def move_to_cookie(request: Request, s: AuthSession = Depends(current_session)):
    """A session signed in before the cookie (Bearer token in the tab) moves into the cookie, without a new sign-in."""
    token = request.state.session_token
    left = int((_aware(s.expires_at) - datetime.now(timezone.utc)).total_seconds())
    queue_cookie(request, SESSION_COOKIE, token, left)
    return CsrfOut(csrf=csrf_for(s.id))


@router.post("/auth/back", response_model=AuthOut)
def back_to_admin(request: Request, db: Session = Depends(get_db)):
    """The administrator stops working in a user's account (or its 30 minutes are over): that session ends and their
    own sign-in, kept in its own cookie, is the session again."""
    check_origin(request)
    queue_cookie(request, BACK_COOKIE)
    imp = session_of(db, request.cookies.get(SESSION_COOKIE))
    if imp is not None and imp.impersonator_id:
        worked_as = db.get(User, imp.user_id)
        request.state.actor = {"id": imp.user_id, "role": worked_as.role if worked_as else "user", "imp": imp.impersonator_id}
        db.delete(imp)
        db.commit()
    token = request.cookies.get(BACK_COOKIE)
    own = session_of(db, token)
    admin = own and db.get(User, own.user_id)
    if own is None or own.impersonator_id or admin is None or not admin.is_active or admin.role != "admin":
        queue_cookie(request, SESSION_COOKIE)
        raise ApiError(401, "Войдите снова")
    left = int((_aware(own.expires_at) - datetime.now(timezone.utc)).total_seconds())
    queue_cookie(request, SESSION_COOKIE, token, left)
    return AuthOut(csrf=csrf_for(own.id), user=user_out(db, admin), onboarded=onboarded(db, admin))


def _confirm_password(db: Session, u: User, password: str, request: Request) -> None:
    hit(db, [(5, ("confirm", str(u.id), client_ip(request)))])
    if not verify_password(password, u.password_hash):
        raise ApiError(422, "Неверный текущий пароль")
    clear(db, "confirm", str(u.id), client_ip(request))


@router.post("/auth/password", response_model=AuthOut)
def change_password(body: PasswordChangeIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ends every session of the user; the answer carries the new one."""
    _confirm_password(db, u, body.current, request)
    if why := passwords.problem_with(body.new, u.email):
        raise ApiError(422, why)
    u.password_hash = hash_password(body.new)
    u.must_change_password = False
    revoke_sessions(db, u.id)
    db.commit()
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=user_out(db, u), onboarded=onboarded(db, u))


@router.get("/auth/sessions", response_model=list[SessionOut])
def list_sessions(s: AuthSession = Depends(current_session), db: Session = Depends(get_db)):
    """Where the person is signed in now: every live session of this user, the current one marked."""
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == s.user_id).order_by(AuthSession.created_at.desc())).all()
    aware = _aware
    return [SessionOut(id=r.id, device=r.device, createdAt=aware(r.created_at).isoformat(), expiresAt=aware(r.expires_at).isoformat(),
                       current=r.id == s.id) for r in rows if aware(r.expires_at) > now]


@router.post("/auth/sessions/others", response_model=Ok)
def end_other_sessions(s: AuthSession = Depends(current_session), db: Session = Depends(get_db)):
    """Signs out every device except this one."""
    db.execute(delete(AuthSession).where(AuthSession.user_id == s.user_id, AuthSession.id != s.id))
    db.commit()
    return Ok()


@router.post("/auth/sessions/all", response_model=Ok)
def end_all_sessions(s: AuthSession = Depends(current_session), db: Session = Depends(get_db)):
    """Signs out every device, this one included: the client drops its token afterwards."""
    revoke_sessions(db, s.user_id)
    db.commit()
    return Ok()


@router.delete("/auth/sessions/{session_id}", response_model=Ok)
def end_session(session_id: str, s: AuthSession = Depends(current_session), db: Session = Depends(get_db)):
    """Ends one of the person's own sessions; another person's id answers 404, never 403."""
    row = db.get(AuthSession, session_id)
    if row is None or row.user_id != s.user_id:
        raise ApiError(404, "Сессия не найдена")
    db.delete(row)
    db.commit()
    return Ok()


@router.get("/me", response_model=UserOut)
def me(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, u)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfilePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    sent = body.model_fields_set
    if body.name:
        u.name = body.name.strip()
    if body.city:
        u.city = body.city.strip()
    if body.timezone:
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ApiError(422, f"Неизвестный часовой пояс: {body.timezone}") from None
        u.timezone = body.timezone
    # plan fields: sent null = back to the automatic value, not sent = unchanged
    # a value typed while the automatic one exists overrides it; otherwise it only fills the gap until it can be computed
    snap = Snapshot(db, u)
    if "plannedIncome" in sent:
        v = body.plannedIncome
        u.planned_income_minor = None if v is None else to_minor(v)
        u.planned_income_override = v is not None and bool(snap.confirmed_incomes)
        u.planned_income_set_on = None if v is None else snap.as_of
    if "essentialExpenses" in sent:
        v = body.essentialExpenses
        auto = snap.essential.auto_minor is not None and snap.essential.everyday_known
        u.essential_expenses_minor = None if v is None else to_minor(v)
        u.essential_override = v is not None and auto
        u.essential_set_on = None if v is None else snap.as_of
    if "workHours" in sent:
        u.work_hours_month = body.workHours
    if "dependents" in sent:
        u.dependents = body.dependents
    for field, attr in (("indexPayments", "index_payments"), ("indexIncome", "index_income")):
        if field in sent:
            setattr(u, attr, bool(getattr(body, field)))
    if "phone" in sent:
        phone = (body.phone or "").strip()
        if phone and not re.fullmatch(r"\+?[0-9 ()\-]{6,24}", phone):
            raise ApiError(422, "Телефон: только цифры, пробелы, скобки и дефис, например +7 700 123 45 67")
        u.phone = phone or None
    if body.tourDone and u.tour_seen_at is None:
        u.tour_seen_at = datetime.now(timezone.utc)
    if body.language:
        u.language = body.language
    if "avatar" in sent:
        if body.avatar and not re.fullmatch(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+", body.avatar):
            raise ApiError(422, "Аватар: PNG, JPEG или WebP")
        u.avatar = body.avatar or None
    if body.shareCategoryVotes is not None and body.shareCategoryVotes != u.share_category_votes:
        u.share_category_votes = body.shareCategoryVotes
        if not body.shareCategoryVotes:
            merchant_hints.forget(db, u)  # switched off: the votes leave the shared registry at once
    db.commit()
    return user_out(db, u)


def _erase(db: Session, u: User) -> None:
    merchant_hints.forget(db, u)  # before the votes are deleted below: the shared registry is rebuilt without them
    db.execute(delete(AccountShare).where((AccountShare.owner_id == u.id) | (AccountShare.observer_id == u.id)))
    for model in (GoalContribution, ObligationAmount, ObligationPaidMark, SavingsMask, IncomeLink, ObligationLink, ObligationMatchRule, IncomeAllocation, AllocationRule, DailyNeed, AmountRule, AmountOverride, InsightState, ForecastRun,
                  PlannedSettlement, Goal, PlannedPayment, TransactionEdit, Transaction, TransferRequest, ImportBatch,
                  AccountCheckpoint, StatementLink, Account, MerchantRule, Obligation, IncomeSource, Asset, SavedScenario,
                  InsightDismissal, ResilienceSnapshot, ProgressAward, CategoryPref, MerchantVote, MerchantHintDismissal,
                  UserSubcategory, SubcategoryAnswer, SubcategorySkip, MerchantSub, TxSub, Category, Challenge, PushSubscription, MerchantAlias, SpendGroup, SpendTarget, SubscriptionDecision, SavingsSkip,
                  AssistantMessage, AssistantEvent, StoryView, EmailOutbox):
        db.execute(delete(model).where(model.user_id == u.id))
    for table in reversed(Base.metadata.sorted_tables):  # a table added later is erased too, never forgotten
        if "user_id" in table.c and table.name != "auth_sessions":
            db.execute(delete(table).where(table.c.user_id == u.id))
    u.planned_income_minor = u.planned_income_set_on = u.essential_expenses_minor = u.essential_set_on = None
    u.work_hours_month, u.planned_income_override, u.essential_override = None, False, False
    u.insight_settings, u.name, u.city, u.timezone = None, "Пользователь", "", "Asia/Almaty"
    u.phone, u.avatar, u.companion_hidden, u.tour_seen_at = None, None, False, None
    u.notifications_read = None
    revoke_sessions(db, u.id)


@router.delete("/me", response_model=Ok)
def delete_my_data(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Erases every record, the name and the city and ends every session. Only the sign-in (email, password) is kept;
    POST /me/delete-account removes that too."""
    _erase(db, u)
    db.commit()
    return Ok()


@router.post("/me/delete-account", response_model=Ok)
def delete_account(body: PasswordIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    _confirm_password(db, u, body.password, request)
    _erase(db, u)
    db.flush()
    db.delete(u)
    db.commit()
    return Ok()


@router.post("/me/consent", response_model=UserOut)
def give_consent(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """For accounts created before consent was asked at sign-up."""
    u.consent_at, u.consent_version = datetime.now(timezone.utc), CONSENT_VERSION
    db.commit()
    return user_out(db, u)


SECRET_COLUMNS = {"users": {"password_hash"}}


def _plain(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


@router.get("/me/export")
def export_my_data(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everything stored about the person, as JSON: the profile (without the password hash) and every table that has
    their user_id. Money is in minor units (tiyn), as stored."""
    out: dict = {"exportedAt": datetime.now(timezone.utc).isoformat(), "format": "zapas-export-1", "tables": {}}
    for table in Base.metadata.sorted_tables:
        if table.name == "users":
            cond = table.c.id == u.id
        elif table.name == "auth_sessions":
            continue
        elif "user_id" in table.c:
            cond = table.c.user_id == u.id
        elif table.name == "account_shares":
            cond = (table.c.owner_id == u.id) | (table.c.observer_id == u.id)
        else:
            continue
        hidden = SECRET_COLUMNS.get(table.name, set())
        rows = db.execute(select(table).where(cond)).mappings().all()
        out["tables"][table.name] = [{k: _plain(v) for k, v in r.items() if k not in hidden} for r in rows]
    return JSONResponse(out, headers={"Content-Disposition": 'attachment; filename="zapas-export.json"'})
