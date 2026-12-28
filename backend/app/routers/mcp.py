"""The MCP server for outside AI clients, and the person's own page to connect them (ADR-0013).

/mcp answers only to a personal token (Authorization: Bearer mcp_...), never to the cookie of a session: a page of
another site cannot use it, and a token opens nothing else. The page of tokens is for the signed-in person."""
import json

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import hit
from app.core.security import current_user
from app.deps import gate
from app.models import McpToken, User
from app.schemas import McpCallOut, McpCallsOut, McpTokenCreatedOut, McpTokenIn, McpTokenOut, McpTokensOut, ScopeOut
from app.services import mcp_oauth, mcp_server, mcp_tokens

router = APIRouter(tags=["mcp"])
own = APIRouter(tags=["mcp"], dependencies=[Depends(gate("assistant"))])
MAX_BODY = 20_000


def _out(t: McpToken) -> McpTokenOut:
    return McpTokenOut(id=t.id, name=t.name, prefix=t.prefix, scopes=t.scopes, createdAt=t.created_at.isoformat(),
                       expiresAt=t.expires_at.isoformat(), lastUsedAt=t.last_used_at.isoformat() if t.last_used_at else None)


@router.post("/mcp", include_in_schema=False)
async def mcp(request: Request, db: Session = Depends(get_db)):
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        raise ApiError(403, "Запрос с чужого сайта отклонён")
    scheme, _, raw = request.headers.get("authorization", "").partition(" ")
    found = mcp_tokens.authenticate(db, raw.strip()) if scheme.lower() == "bearer" else None
    if found is None:
        meta = mcp_oauth.resource_metadata_url(str(request.base_url))  # where an OAuth client finds how to sign in
        raise ApiError(401, "Нужен действующий токен доступа", headers={"WWW-Authenticate": f'Bearer resource_metadata="{meta}"'})
    token, u = found
    hit(db, [(120, ("mcp", str(token.id))), (1500, ("mcp-all",))])
    body = await request.body()
    if len(body) > MAX_BODY:
        raise ApiError(413, "Слишком большой запрос")
    try:
        message = json.loads(body)
    except ValueError:
        return Response(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}),
                        media_type="application/json")
    answer = mcp_server.handle(db, token, u, message)
    db.commit()
    if answer is None:
        return Response(status_code=202)
    return Response(json.dumps(answer, ensure_ascii=False), media_type="application/json")


@router.get("/mcp", include_in_schema=False)
def mcp_get():
    return Response(status_code=405, headers={"Allow": "POST"})  # no stream to open: the client falls back to POST


@own.get("/assistant/mcp/tokens", response_model=McpTokensOut)
def tokens(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return McpTokensOut(items=[_out(t) for t in mcp_tokens.active(db, u)],
                        scopes=[ScopeOut(id=s, title=mcp_tokens.TITLES[s]) for s in mcp_tokens.scopes()],
                        days=list(mcp_tokens.DAYS), max=mcp_tokens.MAX_ACTIVE)


@own.post("/assistant/mcp/tokens", response_model=McpTokenCreatedOut, status_code=201)
def make_token(body: McpTokenIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    hit(db, [(10, ("mcp-token", str(u.id)))])
    t, raw = mcp_tokens.create(db, u, body.name, body.scopes, body.expiresInDays)
    db.commit()
    return McpTokenCreatedOut(**_out(t).model_dump(), token=raw)  # the only time the token is shown


@own.delete("/assistant/mcp/tokens/{token_id}", response_model=McpTokensOut)
def revoke_token(token_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    mcp_tokens.revoke(db, u, token_id)
    db.commit()
    return tokens(u, db)


@own.get("/assistant/mcp/calls", response_model=McpCallsOut)
def calls(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return McpCallsOut(items=[McpCallOut(id=c.id, token=name, method=c.method, tool=c.tool, ok=c.ok,
                                         createdAt=c.created_at.isoformat()) for c, name in mcp_tokens.recent_calls(db, u)])
