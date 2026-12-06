# Large statements on a small host

What was checked for a ~310 KB statement (about 4–5 thousand operations) on the free Render instance (512 MB, 0.1 CPU):

- Size limits: 10 MB for a file (11 MB for the whole request), 256 KB for every other request. 310 KB is far below.
- Vercel does not proxy API calls: the frontend calls `VITE_API_URL` (the Render address) directly, so Vercel's 4.5 MB body limit does not apply.
- Upload rate limit: 40 parses per user per 15 minutes. Preview and import each parse the file, so it is 20 statements.
- Memory: pdfplumber kept every page it had read, so a long statement took 400+ MB in the parser process and the host killed the whole instance. The browser then saw a proxy error without CORS headers, i.e. only «Failed to fetch». Pages are now released one by one (~60 MB flat).
- Time: `PARSE_TIMEOUT` (default 80 s, was 25 s) is the limit for one parse; keep it under the host's 100 s request limit. `PARSE_MEMORY_MB` (default 1024) caps the parser process, so a runaway file ends with a message instead of killing the instance; on 512 MB hosts 400 is reasonable.
- Errors: any unexpected 500 now passes through CORS, so the page reads the reason. The page also checks the size before sending, waits up to 150 s and explains timeouts, rate limits and proxy errors.

Tests: `backend/tests/test_large_statement.py` (needs the DejaVu font; set `FIXTURE_FONT` to its path on a Mac), `frontend/src/lib/http-errors.test.ts`.
