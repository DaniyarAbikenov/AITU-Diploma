"""Forecast, daily limit, scenarios, overview, explanations: every number stays as it was (tests/golden/numbers.py)."""
import json
import math

import pytest

from tests.golden import numbers


def diff(want, got, at="") -> list[str]:
    if isinstance(want, dict) and isinstance(got, dict):
        out = [f"{at}.{k}: " + ("gone" if k in want else "new") for k in want.keys() ^ got.keys()]
        return out + [d for k in want.keys() & got.keys() for d in diff(want[k], got[k], f"{at}.{k}")]
    if isinstance(want, list) and isinstance(got, list):
        if len(want) != len(got):
            return [f"{at}: {len(want)} items -> {len(got)}"]
        return [d for i, (a, b) in enumerate(zip(want, got, strict=True)) for d in diff(a, b, f"{at}[{i}]")]
    if isinstance(want, float) or isinstance(got, float):  # the last bits may differ between processors
        same = isinstance(want, (int, float)) and isinstance(got, (int, float)) and math.isclose(want, got, rel_tol=1e-9, abs_tol=1e-9)
        return [] if same else [f"{at}: {want} -> {got}"]
    return [] if want == got and type(want) is type(got) else [f"{at}: {want!r} -> {got!r}"]


@pytest.fixture(scope="module")
def both() -> tuple[dict, dict]:
    return json.loads(numbers.FILE.read_text()), numbers.collect()


@pytest.mark.parametrize("person", ["steady", "short", "foreign"])
def test_numbers_are_unchanged(both, person):
    changes = diff(both[0][person], both[1][person])
    assert not changes, f"{len(changes)} changes:\n" + "\n".join(changes[:40])
