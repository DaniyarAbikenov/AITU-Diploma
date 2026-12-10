"""Debt-to-income (КДН): the one set of thresholds for the whole service (docs/architecture/sources-of-truth.md, SoT-007).

Below 30 % of income the load is comfortable, from 50 % banks see a risk; in between it needs attention. The
resilience index, the smart cards (the default of the user's own threshold) and the debts screen read these values;
frontend/src/lib/finance.ts keeps a copy for the debt simulation until the screens read the level from the API
(plan step 8), and tests/test_sources_of_truth.py checks that the copy matches."""

OK_BELOW = 0.30  # comfortable below this share of income
RISK_FROM = 0.50  # a risk from this share of income


def level(ratio: float) -> str:
    """"ok", "warn" or "risk" for a debt-to-income ratio (a share of income, 0.3 = 30 %)."""
    return "ok" if ratio < OK_BELOW else "warn" if ratio < RISK_FROM else "risk"
