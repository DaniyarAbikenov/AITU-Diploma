"""The MCP server (Model Context Protocol, JSON-RPC 2.0 over plain HTTP POST), ADR-0013.

It serves the read-only tools of services/assistant_tools to an outside AI client the person connected with a token.
No state between requests, no streaming, no resources and no prompts: initialize, ping, tools/list and tools/call.
A tool outside the token's scopes does not exist for that client: it is not listed and a call reads as unknown."""
import json

from sqlalchemy.orm import Session

from app.models import McpToken, User
from app.services import assistant_tools, knowledge_search, mcp_tokens

VERSIONS = ("2025-06-18", "2025-03-26")
INSTRUCTIONS = ("Цифры из приложения о личных деньгах: лимит на день, риск нехватки, траты месяца, запас, предложение "
                "сэкономить, объяснения приложения и, если человек разрешил, его операции. Только чтение. Называй суммы и "
                "даты только из ответов инструментов.")


def _descriptor(name: str) -> dict:
    if name in assistant_tools.PUBLIC:
        return {"name": name, "description": assistant_tools.PUBLIC[name], "inputSchema": {
            "type": "object", "properties": {"query": {"type": "string", "maxLength": 300}}, "required": ["query"]},
                "annotations": {"readOnlyHint": True}}
    if name in assistant_tools.OPERATIONS:
        return {"name": name, "description": assistant_tools.OPERATIONS[name], "inputSchema": {
            "type": "object", "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90},
                                             "limit": {"type": "integer", "minimum": 1, "maximum": 100}}},
                "annotations": {"readOnlyHint": True}}
    t = assistant_tools.TOOLS[name]
    return {"name": name, "description": t.description, "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": True}}


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(db: Session, token: McpToken, u: User, message: object) -> dict | None:
    """The answer to one JSON-RPC message, or None for a notification (the caller answers 202)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid Request")
    method, rid, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None  # a notification: no answer
    if not isinstance(params, dict):
        return _error(rid, -32602, "Invalid params")
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in VERSIONS else VERSIONS[0]
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "navigator", "version": "1"}, "instructions": INSTRUCTIONS}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        mcp_tokens.journal(db, token, "tools/list", None, True)
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": [_descriptor(n) for n in token.scopes]}}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if not isinstance(name, str) or name not in token.scopes or not isinstance(args, dict):
            mcp_tokens.journal(db, token, "tools/call", name[:40] if isinstance(name, str) else None, False)
            return _error(rid, -32602, "Unknown tool")
        if name in assistant_tools.PUBLIC:
            query = args.get("query")
            if not isinstance(query, str) or not query.strip():
                mcp_tokens.journal(db, token, "tools/call", name, False)
                return _error(rid, -32602, "query is required")
            data = knowledge_search.search(query[:300])
        elif name in assistant_tools.OPERATIONS:
            data = assistant_tools.call_operations(db, u, name, args)
        else:
            data = assistant_tools.call(db, u, name)
        mcp_tokens.journal(db, token, "tools/call", name, True)
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": False}}
    return _error(rid, -32601, "Method not found")
