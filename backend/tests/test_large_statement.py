"""Big statements on a small host: memory stays flat, errors reach the browser readable (with CORS headers)."""
import subprocess
import sys
import uuid

import pytest

from app.core.config import settings
from app.parsers import sandbox
from app.parsers.base import needs_text
from tests import kaspi_fixture as fx
from tests.conftest import API

needs_font = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")
ORIGIN = settings.cors_origins[0]


def _user(client):
    r = client.post(f"{API}/auth/register", json={"email": f"big-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Тест"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}", "Origin": ORIGIN}


def _upload(client, h, data=b"%PDF-1.4 x", path="imports/preview"):
    return client.post(f"{API}/{path}", headers=h, data={"bank": "Kaspi Bank"}, files={"file": ("s.pdf", data, "application/pdf")})


def test_text_is_extracted_for_header_and_last_page_only():
    assert [needs_text(i, 4) for i in range(4)] == [True] * 4  # short statements: every page
    assert [needs_text(i, 100) for i in (0, 1, 2, 50, 98, 99)] == [True, True, False, False, False, True]


@needs_font
def test_long_statement_is_parsed_in_flat_memory():
    data = fx.build_pdf(many=3000)  # ~200 KB, 3000+ operations
    # measured from a fresh small process: on Linux ru_maxrss of a child starts from its parent's size,
    # and RUSAGE_CHILDREN keeps the largest child ever, so inside pytest the number would be pytest's own
    measure = ("import resource, subprocess, sys; "
               "subprocess.run([sys.executable, '-m', 'app.parsers.worker', 'kaspi'], check=True); "
               "print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, file=sys.stderr)")
    p = subprocess.run([sys.executable, "-c", measure], input=data, capture_output=True, cwd=sandbox.ROOT, timeout=120)
    assert b'"ok"' in p.stdout[:10]
    peak = int(p.stderr.split()[-1])
    peak_mb = peak / (1024 * 1024 if sys.platform == "darwin" else 1024)
    assert peak_mb < 150, f"the parser process used {peak_mb:.0f} MB; a 512 MB host would run out of memory"


@needs_font
def test_long_statement_goes_through_preview_and_import(client):
    h = _user(client)
    data = fx.build_pdf(many=3000)
    pre = _upload(client, h, data)
    assert pre.status_code == 200, pre.text
    assert pre.json()["operations"] == 3006 and pre.json()["warnings"] == []
    done = _upload(client, h, data, "imports")
    assert done.status_code == 201, done.text
    assert done.json()["parsed"] == 3006


def test_too_large_file_says_so_and_carries_cors_headers(client):
    r = _upload(client, _user(client), b"0" * 12_000_000)
    assert r.status_code == 413 and "10 МБ" in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == ORIGIN  # without it the browser only prints "Failed to fetch"


def test_unexpected_error_still_carries_cors_headers(client, monkeypatch):
    async def boom(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(sandbox, "parse", boom)
    r = _upload(client, _user(client))
    assert r.status_code == 500 and r.json()["detail"].startswith("Что-то сломалось у нас")
    assert r.headers["access-control-allow-origin"] == ORIGIN and r.headers["x-request-id"]


def test_parse_timeout_is_explained(client, monkeypatch):
    def slow(*_a, **_k):
        raise sandbox.ParseTimeout

    monkeypatch.setattr(sandbox, "_run", slow)
    r = _upload(client, _user(client))
    assert r.status_code == 422 and "по частям" in r.json()["detail"] and str(sandbox.TIMEOUT) in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == ORIGIN


def test_parser_killed_by_the_host_is_explained(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, -9, b"", b""))
    out = sandbox._run(b"x", "kaspi")
    assert out["error"] == "value" and "по частям" in out["message"]


def test_rate_limit_answer_is_readable_in_the_browser(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    h = _user(client)
    codes = [_upload(client, h).status_code for _ in range(41)]
    assert codes[:40] == [422] * 40 and codes[40] == 429
    r = _upload(client, h)
    assert r.headers["access-control-allow-origin"] == ORIGIN
    assert int(r.headers["retry-after"]) > 0
    assert "retry-after" in r.headers["access-control-expose-headers"].lower()  # the page can read how long to wait
