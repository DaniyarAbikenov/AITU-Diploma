"""A compact, framework-independent picture of the /api/v1 contract: routes, response models, field types and what is
required, and the whole OpenAPI document (docs/api/openapi-v1.json), from which the frontend types are generated.
Rebuild both after an intended change: python -m tests.contract.v1_shape"""
import json
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("v1_snapshot.json")
OPENAPI = Path(__file__).parents[3] / "docs" / "api" / "openapi-v1.json"


def openapi() -> dict:
    from app.main import app

    return app.openapi()


def _type(s: dict) -> str:
    if "$ref" in s:
        return s["$ref"].rsplit("/", 1)[-1]
    for k in ("anyOf", "oneOf"):
        if k in s:
            return " | ".join(sorted(_type(x) for x in s[k]))
    if "enum" in s or "const" in s:
        return "enum(" + ",".join(sorted(str(x) for x in s.get("enum", [s.get("const")]))) + ")"
    if s.get("type") == "array":
        return f"[{_type(s.get('items', {}))}]"
    if s.get("type") == "object" and isinstance(s.get("additionalProperties"), dict):
        return f"map<{_type(s['additionalProperties'])}>"
    return s.get("type", "any")


def shape() -> dict:
    from app.main import app

    doc = app.openapi()
    routes, refs = {}, set()
    for path, methods in doc["paths"].items():
        if not path.startswith("/api/v1"):
            continue
        for m, op in methods.items():
            code = next(c for c in op["responses"] if c.startswith("2"))
            sch = op["responses"][code].get("content", {}).get("application/json", {}).get("schema", {})
            routes[f"{m.upper()} {path.removeprefix('/api/v1')}"] = f"{code} {_type(sch)}"
            refs.add(_type(sch).strip("[]"))
    schemas = doc["components"]["schemas"]
    out, todo = {}, [r for r in refs if r in schemas]
    while todo:
        name = todo.pop()
        if name in out:
            continue
        s = schemas[name]
        req = set(s.get("required", []))
        out[name] = {k: _type(v) + ("" if k in req else "?") for k, v in sorted(s.get("properties", {}).items())}
        todo += [x for x in schemas if x not in out and any(x in t.replace("[", " ").replace("]", " ").replace("?", " ").replace("<", " ")
                                                            .replace(">", " ").split() for t in out[name].values())]
    return {"routes": dict(sorted(routes.items())), "schemas": dict(sorted(out.items()))}


if __name__ == "__main__":
    SNAPSHOT.write_text(json.dumps(shape(), ensure_ascii=False, indent=1) + "\n")
    OPENAPI.write_text(json.dumps(openapi(), ensure_ascii=False, indent=1, sort_keys=True) + "\n")
