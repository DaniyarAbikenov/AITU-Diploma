"""The path, challenge, assistant, savings messages, stories."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.inputs import MAX_MONEY
from app.schemas.common import InModel


class PathSettingsIn(InModel):
    companionHidden: bool


class PathStationOut(BaseModel):
    id: str
    label: str
    skill: str
    xp: int
    hint: str
    status: str  # done | current | ahead
    doneOn: str | None


class PathAwardOut(BaseModel):
    id: str
    label: str
    xp: int


class PathEventIn(InModel):
    type: Literal["visit"]  # the only thing taken on the client's word


class PathActionOut(BaseModel):
    id: str
    label: str
    xp: int
    done: bool


class PathOut(BaseModel):
    xp: int  # all XP paid so far
    level: int
    levelXp: int  # XP inside the current level
    levelSize: int
    current: str | None  # the first station not passed yet
    today: list[PathActionOut]  # the daily actions and what of them is done
    todayXp: int
    capXp: int
    yesterday: list[PathAwardOut]
    stations: list[PathStationOut]
    companionHidden: bool
    model: str


class PathSyncOut(PathOut):
    new: list[PathAwardOut]  # stations paid by this very request
    newActions: list[PathAwardOut]  # daily actions paid by this very request
    levelUp: bool


class ChallengeIn(InModel):
    category: str = Field(min_length=1, max_length=40)
    limit: float = Field(gt=0, le=MAX_MONEY)  # tenge for the seven days


class ChallengeStateOut(BaseModel):
    category: str
    name: str
    limit: float
    spent: float
    usual: float  # the average week of the four before the start
    startsOn: str
    endsOn: str
    daysLeft: int
    finished: bool
    known: bool  # the operations of the whole week have arrived
    saved: float | None = None
    reserveDays: int | None = None  # what the saved money is worth in days of essential expenses


class ChallengeChoiceOut(BaseModel):
    category: str
    name: str
    usual: float
    suggested: float


class ChallengeOut(BaseModel):
    current: ChallengeStateOut | None = None
    choices: list[ChallengeChoiceOut] = []


class PushKeyOut(BaseModel):
    key: str | None = None


class PushSubscriptionIn(InModel):
    endpoint: str = Field(min_length=10, max_length=600)


class AssistantQuestionOut(BaseModel):
    id: str
    text: str


class AssistantOut(BaseModel):
    questions: list[AssistantQuestionOut]
    model: bool  # a local model retells the answers; false: the answers of the code as they are


class AssistantAskIn(InModel):
    question: str = Field(min_length=1, max_length=20)


class AssistantAnswerOut(BaseModel):
    question: str
    answer: str
    source: Literal["model", "template"]
    asOf: str


class AssistantChatIn(InModel):
    text: str = Field(min_length=1, max_length=300)


class AssistantChatOut(BaseModel):
    answer: str
    source: Literal["model", "template"]
    tools: list[str]  # which figures the answer rests on
    sources: list[str]  # the pages of general knowledge it quotes
    asOf: str


class ChatTurnOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    text: str
    source: Literal["model", "template"] | None  # answers only
    tools: list[str]
    sources: list[str]
    createdAt: str


class ChatHistoryOut(BaseModel):
    items: list[ChatTurnOut]  # oldest first, at most the last hundred


class McpTokenIn(InModel):
    name: str = Field(min_length=1, max_length=40)
    scopes: list[str] = Field(min_length=1, max_length=10)  # the tools the client may use
    expiresInDays: Literal[30, 90, 365] = 90


class McpTokenOut(BaseModel):
    id: int
    name: str
    prefix: str
    scopes: list[str]
    createdAt: str
    expiresAt: str
    lastUsedAt: str | None


class McpTokenCreatedOut(McpTokenOut):
    token: str  # shown once, never again


class ScopeOut(BaseModel):
    id: str
    title: str  # what the client sees through it, in plain words


class McpTokensOut(BaseModel):
    items: list[McpTokenOut]
    scopes: list[ScopeOut]
    days: list[int]
    max: int


class McpCallOut(BaseModel):
    id: int
    token: str
    method: str
    tool: str | None
    ok: bool
    createdAt: str


class McpCallsOut(BaseModel):
    items: list[McpCallOut]  # the last fifty, newest first


class MessageOut(BaseModel):
    id: str
    kind: Literal["payday_plan", "milestone", "missed", "no_income"]
    level: str
    facts: dict
    status: str
    createdAt: str


class FeedOut(BaseModel):
    enabled: bool
    items: list[MessageOut]
    unread: int


class MessageActionIn(InModel):
    action: Literal["read", "saved", "later", "off", "dismiss"]
    plannedId: int | None = None
    amount: float | None = Field(default=None, gt=0, le=MAX_MONEY)


class NudgesIn(InModel):
    enabled: bool


class PaydayPayoutOut(BaseModel):
    date: str
    amount: float
    transactionIds: list[str] = []


class PaydayRowOut(BaseModel):
    """A row of «Распределить зарплату» with the value the window opens with."""
    key: str
    type: Literal["reserve", "goal", "planned", "own"]
    id: str | None = None
    name: str
    mode: Literal["fixed", "percent"]
    value: float  # tenge, or percent of the payout
    amount: float
    saved: float | None = None
    total: float | None = None
    due: str | None = None
    payouts: int | None = None


class PaydaySplitItemOut(BaseModel):
    key: str
    type: Literal["reserve", "goal", "planned", "own"]
    name: str
    amount: float
    held: bool  # taken off the daily limit until marked done
    done: bool


class PaydaySplitOut(BaseModel):
    """The salary as the person split it; there until the day before the next payout."""
    date: str
    until: str
    keep: bool
    total: float
    items: list[PaydaySplitItemOut]


class PaydayShareOut(BaseModel):
    pct: int
    reason: Literal["history", "stretch", "cut", "default"]
    periods: int


class PaydayHeavyOut(BaseModel):
    plannedId: str
    name: str
    due: str
    total: float
    saved: float
    left: float
    payouts: int
    amount: float
    asked: float
    status: Literal["full", "partial", "none"]


class PaydayGoalOut(BaseModel):
    goalId: str
    name: str
    amount: float


class PaydayVariantOut(BaseModel):
    sharePct: int
    saved: float
    living: float
    perDay: float
    perDayUntil: str | None = None  # the last day of `perDay` when a planned income comes later in the period
    perDayLater: float | None = None  # a day after that
    reserve: float = 0
    goals: list[PaydayGoalOut]


class PaydayStageOut(BaseModel):
    """The money after the payments and the needs by the end of a stretch between planned incomes."""
    days: int
    until: str
    money: float
    needs: float


class PaydayOut(BaseModel):
    status: Literal["ready", "gap", "no_payout", "no_needs", "no_limit", "off"]
    applied: bool = False
    payout: PaydayPayoutOut | None = None
    available: float | None = None
    coming: float | None = None  # planned incomes sure to come before the next payout
    mandatory: float | None = None
    needs: float | None = None
    cushion: float | None = None
    free: float | None = None
    canSave: float | None = None  # the part of `free` that has already come: only it can be put aside
    shortfall: float | None = None
    until: str | None = None
    days: int | None = None
    stages: list[PaydayStageOut] = []
    share: PaydayShareOut | None = None
    heavy: list[PaydayHeavyOut] = []
    variants: dict[str, PaydayVariantOut] = {}
    rows: list[PaydayRowOut] = []
    split: PaydaySplitOut | None = None


class PaydayLineIn(InModel):
    type: Literal["reserve", "goal", "planned", "own"]
    id: int | None = None  # a goal or a planned payment
    name: str | None = Field(default=None, max_length=80)  # an own item
    amount: float | None = Field(default=None, gt=0, le=MAX_MONEY)
    percent: float | None = Field(default=None, gt=0, le=100)  # of the payout, instead of `amount`

    @model_validator(mode="after")
    def whole(self):
        if (self.amount is None) == (self.percent is None):
            raise ValueError("Укажите сумму или процент")
        if self.type in ("goal", "planned") and self.id is None:
            raise ValueError("Укажите цель или платёж")
        if self.type == "own" and not (self.name or "").strip():
            raise ValueError("Укажите название пункта")
        return self


class PaydayApplyIn(InModel):
    lines: list[PaydayLineIn] = Field(max_length=50)
    suggested: float = Field(ge=0, le=MAX_MONEY)
    keep: bool = False  # open the next payout's window with the same rows


class PaydayDoneIn(InModel):
    key: str = Field(max_length=40)


class StoryCardOut(BaseModel):
    key: str
    title: str
    value: float | int | None = None
    unit: str | None = None
    text: str
    extra: dict = {}


class MonthStoryOut(BaseModel):
    period: str
    eligible: bool
    reason: str | None = None
    coverage: float = 0
    cards: list[StoryCardOut] = []


class StoryBannerOut(BaseModel):
    period: str | None = None


class StorySeenIn(InModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    completed: bool = False
