import urllib.error

import pytest

from app.services import stat_http


class _Page:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        return self.body[:n]


def _patch(monkeypatch, outcomes):
    calls = []

    def fake(req, timeout):
        calls.append(req.full_url)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(stat_http.urllib.request, "urlopen", fake)
    return calls


def test_a_dropped_connection_is_tried_again(monkeypatch):
    pauses = []
    calls = _patch(monkeypatch, [TimeoutError("slow"), ConnectionResetError(), _Page(b"ok")])
    assert stat_http.read("https://stat.gov.kz/x", "t", 5, 100, sleep=pauses.append) == b"ok"
    assert len(calls) == 3 and pauses == [5, 20]


def test_gives_up_after_the_last_attempt(monkeypatch):
    calls = _patch(monkeypatch, [TimeoutError()] * 3)
    with pytest.raises(OSError):
        stat_http.read("https://stat.gov.kz/x", "t", 5, 100, sleep=lambda s: None)
    assert len(calls) == 3


def test_a_client_error_is_final_but_a_server_error_is_not(monkeypatch):
    err = lambda code: urllib.error.HTTPError("u", code, "m", {}, None)  # noqa: E731
    calls = _patch(monkeypatch, [err(404)])
    with pytest.raises(urllib.error.HTTPError):
        stat_http.read("https://stat.gov.kz/x", "t", 5, 100, sleep=lambda s: None)
    assert len(calls) == 1
    calls = _patch(monkeypatch, [err(503), _Page(b"ok")])
    assert stat_http.read("https://stat.gov.kz/x", "t", 5, 100, sleep=lambda s: None) == b"ok"
