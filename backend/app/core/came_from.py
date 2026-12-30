"""Where a new person came from: a short label of ours in the link (`?src=instagram`, `t.me/<bot>?start=instagram`), kept
with the account at sign-up. Only the label: never the address of the previous page. A label that does not look like one
is dropped, it never stops a sign-up."""
import re

MAX_LEN = 32
_LABEL = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")


def clean(value: str | None) -> str | None:
    v = (value or "").strip().lower()
    return v if _LABEL.fullmatch(v) else None
