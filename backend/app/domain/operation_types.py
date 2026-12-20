"""What an operation is for the totals: income, earned income or spending. The one place these rules live."""

INCOME_KINDS = {"income", "income_salary", "income_other", "income_interest"}


def is_income(user_kind: str | None, amount: int, savings_topup: bool = False) -> bool:
    if savings_topup:
        return False
    if user_kind in INCOME_KINDS:
        return True
    if user_kind in ("expense",):
        return False
    return amount > 0  # no type set, or a transfer to/from a person: by the sign


def spending(user_kind: str | None, amount: int, savings_topup: bool = False, extra: int = 0) -> int:
    """What the operation adds to spending, by the rule of `months`: its amount as a positive number for an expense, a
    negative one for a refund (an incoming amount marked "expense"), 0 for income; less its early loan repayment part
    (`extra`, from `debt_extra`). Amounts in tenge."""
    return 0 if is_income(user_kind, amount, savings_topup) else -amount - extra


def is_received_income(user_kind: str | None, category: str, amount: int) -> bool:
    """Income the user earned (debt-to-income, "income came this month"): an incoming operation of an income type the
    user set, or of the income category when no type is set. A refund or money from a person is not earned income."""
    if amount <= 0:
        return False
    return user_kind in INCOME_KINDS if user_kind else category == "income"

