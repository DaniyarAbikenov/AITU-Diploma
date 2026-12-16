"""The image installs requirements.txt only: a library the app imports must be there, not just in the dev lock."""
import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = {"jwt": "pyjwt", "sentry_sdk": "sentry-sdk"}  # where the import name differs
COMES_WITH = {"starlette", "pydantic_core"}  # parts of fastapi and pydantic


def _imports():
    for f in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Import):
                yield from (a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                yield node.module.split(".")[0]


def test_every_import_of_the_app_is_in_the_image():
    locked = {line.split("==")[0].split("[")[0].lower() for line in (ROOT / "requirements.txt").read_text().splitlines()
              if "==" in line and not line.startswith(" ")}
    used = set(_imports()) - set(sys.stdlib_module_names) - {"app"} - COMES_WITH
    assert not {n for n in used if PACKAGE.get(n, n).lower() not in locked}
