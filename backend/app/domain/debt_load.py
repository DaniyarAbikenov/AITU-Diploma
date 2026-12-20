"""Thresholds of the debt load: one set for the debts screen, the cards and the resilience index (SoT-005)."""

OK_BELOW = 0.30  # comfortable below this share of income
RISK_FROM = 0.50  # a risk from this share of income


def level(ratio: float) -> str:
    """"ok", "warn" or "risk" for a debt-to-income ratio (a share of income, 0.3 = 30 %)."""
    return "ok" if ratio < OK_BELOW else "warn" if ratio < RISK_FROM else "risk"

