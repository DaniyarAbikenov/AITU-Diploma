"""Who may import whom (docs/refactoring-plan.md, 5.1): routers -> services -> domain. Read from the imports themselves,
so a wrong direction fails here and not in a review."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

# routers that still read the database themselves: staff tools and sign-in. The list only gets shorter
READS_DB = {"admin", "admin_crm", "admin_ops", "support", "auth", "email_auth", "oauth", "telegram_app", "passkeys", "challenge", "features", "hidden", "macro", "merchant_defaults", "nudge_feed",
            "path", "shared", "smart", "stories", "subcategories"}


def imports(package: str):
    """(file, imported module) of every import in the package, those inside functions too."""
    for f in sorted((APP / package).rglob("*.py")):
        name = f.relative_to(APP).as_posix()
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Import):
                yield from ((name, a.name) for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module:
                yield name, n.module
                yield from ((name, f"{n.module}.{a.name}") for a in n.names)


def outside(package: str, banned: tuple[str, ...]) -> list[str]:
    return sorted({f"{f}: {m}" for f, m in imports(package) if any(m == b or m.startswith(b + ".") for b in banned)})


def test_the_calculations_know_no_database_and_no_http():
    found = {f"{f}: {m}" for f, m in imports("domain")
             if m.startswith(("app.", "sqlalchemy", "fastapi", "pydantic", "urllib", "httpx"))
             and not m.startswith(("app.domain", "app.catalog"))}
    assert found - {"domain/__init__.py: app."} == set()


def test_services_know_no_routers_and_no_web_framework():
    for package in ("services", "insights", "explain", "stress"):
        assert outside(package, ("app.routers", "app.main", "fastapi", "starlette")) == []


def test_repositories_only_read_the_database():
    assert outside("repositories", ("app.routers", "app.services", "app.insights", "app.schemas", "fastapi")) == []


def test_parsers_only_read_files():
    assert outside("parsers", ("app.routers", "app.services", "app.insights", "fastapi", "sqlalchemy")) == []


def test_routers_do_not_call_each_other():
    assert outside("routers", ("app.routers",)) == []


def test_routers_leave_the_queries_to_services():
    found = {f.removeprefix("routers/").removesuffix(".py") for f, m in imports("routers")
             if m in ("sqlalchemy.select", "sqlalchemy.delete", "sqlalchemy.func", "sqlalchemy.insert", "sqlalchemy.update")}
    assert found <= READS_DB, found - READS_DB
