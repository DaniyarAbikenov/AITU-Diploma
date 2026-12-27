"""Connecting an outside AI client by sign-in (ADR-0013): the discovery documents at the site's root, the client's
self-registration, the token swap, and the person's own consent calls (cookie session). Nothing here reads figures:
the result is the personal token of services/mcp_tokens, which /mcp checks as before."""
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.ratelimit import hit
from app.core.security import current_user
from app.deps import gate
from app.models import User
from app.services import mcp_oauth, mcp_tokens

well_known = APIRouter(tags=["mcp"])  # mounted at the root: the standard puts these documents at /.well-known/
router = APIRouter(tags=["mcp"])
own = APIRouter(tags=["mcp"], dependencies=[Depends(gate("assistant"))])


def base(request: Request) -> str:
    return mcp_oauth.base_url(str(request.base_url))


@well_known.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@well_known.get("/.well-known/oauth-protected-resource/api/v1/mcp", include_in_schema=False)
def protected_resource(request: Request):
    b = base(request)
    return {"resource": f"{b}/api/v1/mcp", "authorization_servers": [b], "bearer_methods_supported": ["header"],
            "scopes_supported": mcp_tokens.scopes()}


@well_known.get("/.well-known/oauth-authorization-server", include_in_schema=False)
def authorization_server(request: Request):
    b = base(request)
    return {"issuer": b, "authorization_endpoint": f"{b}/oauth/mcp", "token_endpoint": f"{b}/api/v1/mcp/oauth/token",
            "registration_endpoint": f"{b}/api/v1/mcp/oauth/register", "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"], "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"], "scopes_supported": mcp_tokens.scopes()}


def _oauth_error(e: mcp_oauth.OauthError, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": e.error, "error_description": e.description}, status_code=status,
                        headers={"Cache-Control": "no-store"})


@router.post("/mcp/oauth/register", include_in_schema=False, status_code=201)
async def register(request: Request, db: Session = Depends(get_db)):
    hit(db, [(30, ("mcp-register",))])
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except ValueError:
        return _oauth_error(mcp_oauth.OauthError("invalid_client_metadata", "Нужен JSON"))
    try:
        out = mcp_oauth.register(db, body)
    except mcp_oauth.OauthError as e:
        return _oauth_error(e)
    db.commit()
    return JSONResponse(out, status_code=201)


@router.post("/mcp/oauth/token", include_in_schema=False)
async def token(request: Request, db: Session = Depends(get_db)):
    hit(db, [(60, ("mcp-oauth-token",))])
    form = await request.form()
    get = lambda k: form.get(k) if isinstance(form.get(k), str) else ""  # noqa: E731
    if get("grant_type") != "authorization_code":
        return _oauth_error(mcp_oauth.OauthError("unsupported_grant_type"))
    try:
        out = mcp_oauth.exchange(db, get("client_id"), get("code"), get("redirect_uri"), get("code_verifier"))
    except mcp_oauth.OauthError as e:
        db.commit()  # a spent code stays spent
        return _oauth_error(e)
    db.commit()
    return JSONResponse(out, headers={"Cache-Control": "no-store"})


class ClientOut(BaseModel):
    name: str
    redirectHost: str


class ConsentIn(BaseModel):
    clientId: str = Field(max_length=48)
    redirectUri: str = Field(max_length=500)
    state: str = Field(default="", max_length=500)
    codeChallenge: str = Field(default="", max_length=128)
    codeChallengeMethod: str = Field(default="", max_length=10)
    scopes: list[str] = Field(default_factory=list, max_length=20)
    expiresInDays: int = 90


class DenyIn(BaseModel):
    clientId: str = Field(max_length=48)
    redirectUri: str = Field(max_length=500)
    state: str = Field(default="", max_length=500)


class BackOut(BaseModel):
    redirectTo: str


@own.get("/assistant/mcp/oauth/client", include_in_schema=False)
def client_info(clientId: str, redirectUri: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = mcp_oauth.client_for(db, clientId, redirectUri)
    return ClientOut(name=c.name, redirectHost=urlsplit(redirectUri).netloc)


@own.post("/assistant/mcp/oauth/approve", include_in_schema=False)
def approve(body: ConsentIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    hit(db, [(20, ("mcp-oauth-approve", str(u.id)))])
    url = mcp_oauth.approve(db, u, body.clientId, body.redirectUri, body.state, body.codeChallenge,
                            body.codeChallengeMethod, body.scopes, body.expiresInDays)
    db.commit()
    return BackOut(redirectTo=url)


@own.post("/assistant/mcp/oauth/deny", include_in_schema=False)
def deny(body: DenyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return BackOut(redirectTo=mcp_oauth.deny(db, body.clientId, body.redirectUri, body.state))
