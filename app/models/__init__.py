"""
Pydantic models for the KeroSystems Scanner.

All data structures are defined here with full type safety.
"""

from app.models.token import (
    TokenOverview,
    TokenSecurity,
    TokenHolder,
    TokenMarket,
    TokenSocial,
    TokenCreation,
    MemeTokenInfo,
    TokenHealth,
    DevAnalysis,
    DevHistory,
    DevToken,
    PriceHistory,
    FirstBuyer,
    FirstBuyersSummary,
    SniperAnalysis,
    BondingCurveStatus,
    SmartMoneyAnalysis,
    SmartMoneyWallet as TokenSmartMoneyWallet,
)
from app.models.scores import (
    ScoreBreakdown,
    ScoreResult,
    Heuristic,
    HeuristicCategory,
)
from app.models.user import (
    User,
    UserTier,
    ScanHistory,
)
from app.models.responses import (
    ScanResponse,
    APIResponse,
    ErrorResponse,
)
from app.models.group import (
    Group,
    GroupType,
    GroupAdmin,
    AdminRole,
    GroupSettings,
    GroupKolSubscription,
)
from app.models.kol import (
    Kol,
    KolTier,
    TokenCall,
    CallSource,
    CallStatus,
    SmartMoneyWallet,
    TrendingToken,
    NotificationLog,
)

__all__ = [
    # Token - Core
    "TokenOverview",
    "TokenSecurity",
    "TokenHolder",
    "TokenMarket",
    "TokenSocial",
    "TokenCreation",
    "MemeTokenInfo",
    "TokenHealth",
    # Token - PumpFun Scanner Extensions
    "DevAnalysis",
    "DevHistory",
    "DevToken",
    "PriceHistory",
    "FirstBuyer",
    "FirstBuyersSummary",
    "SniperAnalysis",
    "BondingCurveStatus",
    "SmartMoneyAnalysis",
    "TokenSmartMoneyWallet",
    # Scores
    "ScoreBreakdown",
    "ScoreResult",
    "Heuristic",
    "HeuristicCategory",
    # User
    "User",
    "UserTier",
    "ScanHistory",
    # Responses
    "ScanResponse",
    "APIResponse",
    "ErrorResponse",
    # Groups
    "Group",
    "GroupType",
    "GroupAdmin",
    "AdminRole",
    "GroupSettings",
    "GroupKolSubscription",
    # KOLs
    "Kol",
    "KolTier",
    "TokenCall",
    "CallSource",
    "CallStatus",
    "SmartMoneyWallet",
    "TrendingToken",
    "NotificationLog",
]
