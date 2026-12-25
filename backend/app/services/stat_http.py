"""One way to read pages of stat.gov.kz. The site is slow and sometimes drops a connection from a foreign address, so a read
is tried a few times with a pause before it counts as failed. A 4xx answer (except 429) is final: asking again won't help."""
import logging
import time
import urllib.error
import urllib.request

ATTEMPTS = 3
PAUSES = (5, 20)  # seconds before the second and the third attempt
log = logging.getLogger(__name__)


def read(url: str, agent: str, timeout: int, limit: int, sleep=time.sleep) -> bytes:
    """Up to `limit` + 1 bytes of the page. Raises OSError (URLError, HTTPError and timeouts included) after the last attempt."""
    for attempt in range(ATTEMPTS):
        req = urllib.request.Request(url, headers={"User-Agent": agent})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https host)
                return r.read(limit + 1)
        except OSError as e:
            final = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
            if final or attempt == ATTEMPTS - 1:
                raise
            log.info("stat.gov.kz, attempt %s of %s failed (%s), trying again", attempt + 1, ATTEMPTS, type(e).__name__)
            sleep(PAUSES[attempt])
    raise AssertionError("unreachable")  # pragma: no cover
