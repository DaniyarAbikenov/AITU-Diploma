from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import came_from, lang, logs, passwords
from app.core.config import CONSENT_VERSION, RESERVED_EMAILS, demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import clear, client_ip, hit
from app.core.reauth import confirm_password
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
from app.models import AuditLog, AuthSession, User
from app.schemas import (
    AuthOut,
    CsrfOut,
    DataFileIn,
    DataFileOut,
    LoginIn,
    Ok,
    PasswordChangeIn,
    PasswordIn,
    ProfilePatch,
    RegisterIn,
    SessionOut,
    UserOut,
)
from app.services import email_tokens, features, identities, profile

router = APIRouter(tags=["auth"])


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
             consent_version=CONSENT_VERSION if body.consent else None, language=lang.current(),
             came_from=came_from.clean(body.cameFrom))
    db.add(u)
    db.flush()
    email_tokens.send(db, u, "confirm")  # a letter with the link; registration does not wait for it
    db.commit()
    request.state.actor = {"id": u.id, "role": u.role}
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=profile.user_out(db, u), onboarded=False)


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
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=profile.user_out(db, u), onboarded=profile.onboarded(db, u))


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
    return AuthOut(csrf=csrf_for(s.id), user=profile.user_out(db, u), onboarded=profile.onboarded(db, u), impersonating=bool(s.impersonator_id))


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
    return AuthOut(csrf=csrf_for(own.id), user=profile.user_out(db, admin), onboarded=profile.onboarded(db, admin))


@router.post("/auth/password", response_model=AuthOut)
def change_password(body: PasswordChangeIn, request: Request, s: AuthSession = Depends(current_session), u: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Ends every session of the user and closes the other ways in; the answer carries the new session."""
    confirm_password(db, u, body.current, request)
    if why := passwords.problem_with(body.new, u.email):
        raise ApiError(422, why)
    u.password_hash = hash_password(body.new)
    u.must_change_password = False
    identities.close_other_doors(db, u, keep_telegram=s.device == "Telegram")
    db.commit()
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=profile.user_out(db, u), onboarded=profile.onboarded(db, u))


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
    return profile.user_out(db, u)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfilePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return profile.update(db, u, body)


@router.delete("/me", response_model=Ok)
def delete_my_data(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Erases every record, the name and the city and ends every session. Only the sign-in (email, password) is kept;
    POST /me/delete-account removes that too."""
    profile.erase(db, u)
    db.commit()
    return Ok()


@router.post("/me/delete-account", response_model=Ok)
def delete_account(body: PasswordIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    confirm_password(db, u, body.password, request)
    profile.erase(db, u)
    db.flush()
    db.delete(u)
    db.commit()
    return Ok()


@router.post("/me/onboarded", response_model=Ok)
def finish_onboarding(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The first-run steps are done or skipped: remembered here, not in the browser."""
    if u.onboarded_at is None:
        u.onboarded_at = datetime.now(timezone.utc)
        db.commit()
    return Ok()


@router.post("/me/consent", response_model=UserOut)
def give_consent(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """For accounts created before consent was asked at sign-up."""
    u.consent_at, u.consent_version = datetime.now(timezone.utc), CONSENT_VERSION
    db.commit()
    return profile.user_out(db, u)


@router.get("/me/export")
def export_my_data(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everything stored about the person, as JSON: the profile (without the password hash) and every table that has
    their user_id. Money is in minor units (tiyn), as stored."""
    return JSONResponse(profile.export(db, u), headers={"Content-Disposition": 'attachment; filename="baiyz-export.json"'})


@router.post("/me/import/preview", response_model=DataFileOut)
def preview_my_import(body: DataFileIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What a file made by GET /me/export would bring into this account, without changing anything. 409 when the
    account already has accounts or operations."""
    hit(db, [(30, ("data-import", str(u.id)))])
    return profile.load_export(db, u, body.model_dump(), commit=False)


@router.post("/me/import", response_model=DataFileOut)
def import_my_data(body: DataFileIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Loads a file made by GET /me/export into this account, which must have no accounts and no operations. New ids,
    this account as the owner; the password, the sign-in, sessions, Telegram, MCP tokens and the chat stay as they are.
    All or nothing."""
    hit(db, [(10, ("data-import", str(u.id)))])
    return profile.load_export(db, u, body.model_dump(), commit=True)
