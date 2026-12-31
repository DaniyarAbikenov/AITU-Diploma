"""Operations and transfers."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import IsoDate
from app.schemas.common import InModel

TxKind = Literal["expense", "income", "income_salary", "income_other", "income_interest", "transfer_own",
                 "transfer_third_party"]


class TransferIn(InModel):
    """Move money between two own accounts: two linked operations, neither income nor expense. requestId makes a
    repeated submit return the first transfer instead of creating a duplicate."""
    fromAccountId: str
    toAccountId: str
    amount: float = Field(gt=0, le=1e12)  # in the source account currency
    toAmount: float | None = Field(default=None, gt=0, le=1e12)  # in the target currency when currencies differ
    date: IsoDate
    note: str | None = Field(default=None, max_length=200)
    requestId: str = Field(min_length=8, max_length=40)
    goalId: str | None = Field(default=None, max_length=20)  # this move is money put towards the goal
    goalWithdraw: bool = False  # ...or, with goalId, money taken out of it: the amount leaves the goal


class TransferCandidate(BaseModel):
    outId: str
    inIds: list[str]


class ManualDuplicate(BaseModel):
    """A manual expense and the statement operation that may be the same spending."""
    manualId: str
    importedId: str


class ManualDuplicateIn(InModel):
    manualId: str
    importedId: str


class LinkIn(InModel):
    outId: str
    inId: str


class TransferPairIn(InModel):
    """Name the account on the other side of an operation that is a move between own accounts."""
    transactionId: str
    accountId: str  # the other account: where the money went to, or where it came from
    amount: float | None = Field(default=None, gt=0, le=1e12)  # on that account, when the currencies differ
    createMissing: bool = False  # record that side by hand when the account has no matching operation


class CategoryHintOut(BaseModel):
    categoryId: str
    share: float | None  # of the people who marked this merchant, rounded to 10 %; None for the catalogue
    basis: Literal["people", "catalog", "base"] = "people"  # catalog: a well-known merchant, people have not decided yet; base: found in the seller list (OpenStreetMap)


class TransactionOut(BaseModel):
    id: str
    date: str
    amount: int | float  # in `currency`, the currency of the operation
    currency: str
    merchant: str
    categoryId: str
    accountId: str | None = None  # null = an operation without an account (its account was deleted)
    needsReview: bool
    # why it is in the review queue: no rule or word fits (unknown), or several categories fit (ambiguous)
    reviewReason: Literal["unknown", "ambiguous"] | None = None
    reviewCandidates: list[str] = []  # ambiguous: the categories that fit, the suggested one first
    internal: bool = False
    # effective operation type: the user's decision if any, otherwise derived from the import
    kind: TxKind = "expense"
    kindSource: Literal["user", "auto"] = "auto"
    source: Literal["import", "manual"] = "import"
    note: str | None = None
    voided: bool = False
    unplanned: bool = False  # a one-off expense: not a habit
    transferGroup: str | None = None
    counterAccountId: str | None = None  # the account on the other side of the transfer, when it is known
    obligationId: str | None = None  # the payment this operation is linked to by a mask
    obligationName: str | None = None
    goalId: str | None = None  # the goal this move between own accounts was put towards
    goalName: str | None = None
    # imported values when the user corrected them (null = no correction)
    original: dict | None = None
    # review queue only: what most people choose for this merchant (services/merchant_hints.py). A suggestion:
    # categoryId above and every total stay as they are until the person accepts it
    hint: CategoryHintOut | None = None


class TxHintIn(InModel):
    accept: bool  # true: take the hinted category; false: «Не то», hide the hint for this merchant


class TransactionEditOut(BaseModel):
    action: str
    before: dict | None = None
    after: dict | None = None
    at: str


class TransactionIn(InModel):
    """A manual operation. amount is signed: negative = money out of the account, positive = money in."""
    accountId: str
    date: IsoDate
    amount: float = Field(ge=-1e12, le=1e12)
    merchant: str = Field(min_length=1, max_length=200)
    category: str | None = None
    kind: TxKind | None = None
    note: str | None = Field(default=None, max_length=200)
    unplanned: bool = False


class TxKindIn(InModel):
    """null removes the user's decision and returns to the imported classification."""
    kind: TxKind | None
    saveRule: bool = False


class RecategorizeIn(InModel):
    """Imported operations accept only `category`; manual ones accept every field."""
    category: str | None = None
    accountId: str | None = None
    date: IsoDate | None = None
    amount: float | None = Field(default=None, ge=-1e12, le=1e12)
    merchant: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=200)
    unplanned: bool | None = None


class BulkCategorizeIn(InModel):
    merchant: str
    category: str


class TxTotalsOut(BaseModel):
    """Income, spending and own moves of the operations a list shows, in tenge (services/analytics.totals)."""
    income: int | float = 0
    expense: int | float = 0
    own: int | float = 0
    unconverted: int = 0  # operations in a currency without any rate: not in the sums
    debtExtra: int | float = 0  # early loan repayments: not in expense (SoT-014)
