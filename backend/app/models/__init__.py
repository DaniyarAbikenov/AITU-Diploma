"""Data model (see docs/architecture.md section 3). Money columns are integer minor units. One module per topic; the
tables are imported from here, so all of them are registered together."""
from app.models.accounts import Account, AccountCheckpoint, Asset, StatementLink  # noqa: F401
from app.models.analytics import (  # noqa: F401
    CacheVersion,
    ForecastRun,
    InsightDismissal,
    InsightState,
    ResilienceSnapshot,
    SavedScenario,
)
from app.models.base import utcnow  # noqa: F401
from app.models.categories import (  # noqa: F401
    Category,
    CategoryPref,
    MerchantAdminRule,
    MerchantHintDismissal,
    MerchantRegistry,
    MerchantRule,
    MerchantSub,
    MerchantVote,
    SellerBase,
    SubcategoryAnswer,
    SubcategorySkip,
    TxSub,
    UserSubcategory,
)
from app.models.engagement import (  # noqa: F401
    AssistantEvent,
    AssistantMessage,
    Challenge,
    ChatTurn,
    McpCall,
    McpToken,
    MerchantAlias,
    OauthClient,
    OauthCode,
    ProgressAward,
    PushSubscription,
    SavingsSkip,
    SpendGroup,
    SpendTarget,
    StoryView,
    SubscriptionDecision,
)
from app.models.goals import Dream, Goal, GoalContribution  # noqa: F401
from app.models.operations import (  # noqa: F401
    ImportBatch,
    ManualDuplicateDismissal,
    SavingsMask,
    Transaction,
    TransactionEdit,
    TransferRequest,
)
from app.models.passkey import PasskeyChallenge, PasskeyCredential  # noqa: F401
from app.models.people import (  # noqa: F401
    AccountShare,
    AuthSession,
    EmailCode,
    EmailToken,
    OAuthState,
    RateCounter,
    User,
    UserIdentity,
)
from app.models.plan import (  # noqa: F401
    AllocationRule,
    AmountOverride,
    AmountRule,
    DailyNeed,
    IncomeAllocation,
    IncomeLink,
    IncomeSource,
    Obligation,
    ObligationAmount,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PlannedPayment,
    PlannedSettlement,
    SalarySplit,
    Window,
    season_factor,
)
from app.models.reference import (  # noqa: F401
    CityPrice,
    FxRate,
    FxRateHistory,
    MacroSeries,
    PeoplePrice,
    ScenarioEntry,
    SystemVariable,
    SystemVariableVersion,
)
from app.models.research import ResearchRow  # noqa: F401
from app.models.staff import AuditLog, EmailOutbox, ErrorLog  # noqa: F401
from app.models.support import ProblemCapture, SupportMessage, SupportThread  # noqa: F401
from app.models.telegram import TelegramCode, TelegramLink, TelegramPending, TelegramSent  # noqa: F401
