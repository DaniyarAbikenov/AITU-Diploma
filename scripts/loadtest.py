#!/usr/bin/env python3
"""Load check of a running stack: virtual people sign up, then keep opening the heavy screens and now and then change
something, which empties their cached answers. Standard library only, so it runs on a bare CI runner.

    python3 scripts/loadtest.py --base http://127.0.0.1:8080 --users 20 --seconds 60 --p95-ms 1500

Exit code 1 when any answer is not a success, or the share of server errors (5xx) or of «busy» answers (429) or the p95 of a screen is over its limit.
The stack must run with RATE_LIMIT=0 (deploy/ci/load.yml): sign-ups from one address are limited otherwise."""
import argparse
import http.cookiejar
import json
import secrets
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

SCREENS = ("money-plan", "insights", "forecast/balance", "forecast/month-end", "resilience", "obligations",
           "savings-start", "goals", "notifications")


class Person:
    def __init__(self, base: str, timeout: float):
        self.base, self.timeout, self.csrf = base, timeout, ""
        self.jar = http.cookiejar.CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, float, str]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if method != "GET" and self.csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        started = time.perf_counter()
        try:
            with self.http.open(req, timeout=self.timeout) as r:
                payload, status = r.read().decode(), r.status
        except urllib.error.HTTPError as e:
            payload, status = e.read().decode(errors="replace"), e.code
        except Exception:  # timeout, reset: counted as a failure of the server
            payload, status = "", 599
        return status, (time.perf_counter() - started) * 1000, payload

    def sign_up(self) -> bool:
        status, _, payload = self.call("POST", "/api/v1/auth/register", {
            "email": f"load-{secrets.token_hex(6)}@example.com", "password": "Load-only-" + secrets.token_hex(6),
            "name": "Load", "consent": True})
        if status not in (200, 201):
            return False
        self.csrf = json.loads(payload).get("csrf", "")
        return bool(self.csrf)


def worker(base, deadline, timeout, samples, errors, lock):
    me = Person(base, timeout)
    if not me.sign_up():
        with lock:
            errors.append("sign-up failed")
        return
    n = 0
    while time.time() < deadline:
        n += 1
        for screen in SCREENS:
            status, ms, _ = me.call("GET", f"/api/v1/{screen}")
            with lock:
                samples.setdefault(screen, []).append((status, ms))
        if n % 4 == 0:  # a change: the cached answers of this person are dropped
            status, ms, _ = me.call("PATCH", "/api/v1/me", {"name": f"Load {n}"})
            with lock:
                samples.setdefault("PATCH me", []).append((status, ms))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--p95-ms", type=float, default=1500, help="limit for the p95 of any one screen")
    ap.add_argument("--max-busy", type=float, default=0.02, help="largest share of 429 answers")
    a = ap.parse_args()
    samples: dict[str, list[tuple[int, float]]] = {}
    errors: list[str] = []
    lock = threading.Lock()
    deadline = time.time() + a.seconds
    threads = [threading.Thread(target=worker, args=(a.base, deadline, a.timeout, samples, errors, lock))
               for _ in range(a.users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    failed = list(errors)
    total = busy = server = other = 0
    print(f"{'screen':<22}{'n':>6}{'p50 ms':>9}{'p95 ms':>9}{'max ms':>9}{'429':>6}{'5xx':>6}")
    for name, rows in sorted(samples.items()):
        ms = sorted(m for _, m in rows)
        p95 = ms[min(len(ms) - 1, int(len(ms) * 0.95))]
        b, s = sum(st == 429 for st, _ in rows), sum(st >= 500 for st, _ in rows)
        other += sum(st < 500 and st != 429 and not 200 <= st < 300 for st, _ in rows)
        total, busy, server = total + len(rows), busy + b, server + s
        print(f"{name:<22}{len(rows):>6}{statistics.median(ms):>9.0f}{p95:>9.0f}{ms[-1]:>9.0f}{b:>6}{s:>6}")
        if p95 > a.p95_ms:
            failed.append(f"{name}: p95 {p95:.0f} ms is over {a.p95_ms:.0f} ms")
    if not total:
        failed.append("no request was made")
    if other:
        failed.append(f"{other} answers were neither 2xx nor 429 (a screen is broken, not slow)")
    if server:
        failed.append(f"{server} answers were 5xx")
    if total and busy / total > a.max_busy:
        failed.append(f"{busy / total:.1%} answers were 429 (limit {a.max_busy:.1%})")
    print(f"requests: {total}, users: {a.users}, seconds: {a.seconds}")
    for f in failed:
        print("FAIL:", f)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
