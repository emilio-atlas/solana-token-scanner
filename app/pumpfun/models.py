"""
Pump.fun Pydantic Models.

Data models for the Pump.fun trend detection module.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Any
from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════════════
# TOKEN MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class PumpfunToken(BaseModel):
    """A Pump.fun token detected from the blockchain."""
    
    id: Optional[int] = None
    mint: str
    name: Optional[str] = None
    symbol: Optional[str] = None
    uri: Optional[str] = None
    creator: str
    curve_address: Optional[str] = None
    
    # Metadata (fetched from URI)
    description: Optional[str] = None
    image_url: Optional[str] = None
    twitter: Optional[str] = None
    telegram: Optional[str] = None
    website: Optional[str] = None
    discord: Optional[str] = None
    metadata_fetched: bool = False
    metadata_error: Optional[str] = None
    
    # Scoring
    shortlist_score: int = 0
    is_shortlisted: bool = False
    shortlisted_at: Optional[datetime] = None
    
    # Enrichment
    is_enriched: bool = False
    enriched_at: Optional[datetime] = None
    price_usd: Optional[Decimal] = None
    market_cap: Optional[Decimal] = None
    liquidity_usd: Optional[Decimal] = None
    volume_24h: Optional[Decimal] = None
    holder_count: Optional[int] = None
    
    # Pump.fun specific metrics
    curve_progress: Optional[float] = None  # 0-100% bonding curve progress
    top_holders_pct: Optional[float] = None  # Top 10 holders as % of supply
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @property
    def has_socials(self) -> bool:
        """Check if token has any social links."""
        return any([self.twitter, self.telegram, self.website, self.discord])
    
    @property
    def social_count(self) -> int:
        """Count of social links."""
        return sum(1 for s in [self.twitter, self.telegram, self.website, self.discord] if s)
    
    class Config:
        from_attributes = True


class TokenWithCluster(PumpfunToken):
    """Token with cluster information."""
    
    cluster_id: Optional[int] = None
    cluster_label: Optional[str] = None
    cluster_size: Optional[int] = None
    similarity_score: Optional[float] = None


# ═══════════════════════════════════════════════════════════════════════════════
# EARLY BUY MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class EarlyBuy(BaseModel):
    """An early buy transaction on a Pump.fun token."""
    
    id: Optional[int] = None
    mint: str
    buyer: str
    sol_in: Decimal
    tokens_received: Optional[Decimal] = None
    block_slot: Optional[int] = None
    tx_signature: str
    bought_at: datetime
    seconds_after_creation: Optional[int] = None
    
    class Config:
        from_attributes = True


class EarlyBuysSummary(BaseModel):
    """Summary of early buys for a token."""
    
    mint: str
    total_buys: int
    unique_buyers: int
    total_sol: Decimal
    avg_sol_per_buy: Decimal
    first_buy_at: Optional[datetime] = None
    last_buy_at: Optional[datetime] = None
    buys_per_minute: float = 0.0
    scout_count: int = 0
    scout_wallets: List[str] = Field(default_factory=list)
    
    # Burst detection (buys in first N seconds)
    burst_count: int = 0
    burst_window_seconds: int = 30
    
    # Raw buy amounts for bundle detection
    buy_amounts: List[Decimal] = Field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════════
# WALLET MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class WalletStats(BaseModel):
    """Statistics for a wallet (potential scout)."""
    
    wallet: str
    early_buys_1h: int = 0
    early_buys_24h: int = 0
    early_buys_7d: int = 0
    early_buys_total: int = 0
    
    avg_entry_seconds: Optional[float] = None
    success_rate: Optional[float] = None
    
    is_scout: bool = False
    scout_tier: Optional[str] = None
    
    is_blacklisted: bool = False
    blacklist_reason: Optional[str] = None
    is_whitelisted: bool = False
    whitelist_reason: Optional[str] = None
    
    tags: List[str] = Field(default_factory=list)
    
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    last_seen: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class DeployerStats(BaseModel):
    """Statistics for a token deployer."""
    
    wallet: str
    deploys_1h: int = 0
    deploys_24h: int = 0
    deploys_7d: int = 0
    deploys_total: int = 0
    
    avg_buyer_count: Optional[float] = None
    avg_token_lifespan_hours: Optional[float] = None
    successful_tokens: int = 0
    
    is_blacklisted: bool = False
    blacklist_reason: Optional[str] = None
    is_whitelisted: bool = False
    whitelist_reason: Optional[str] = None
    
    first_deploy: datetime = Field(default_factory=datetime.utcnow)
    last_deploy: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# ═══════════════════════════════════════════════════════════════════════════════
# CLUSTER MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class Cluster(BaseModel):
    """A semantic cluster of related tokens."""
    
    id: Optional[int] = None
    label: Optional[str] = None
    keywords: List[str] = Field(default_factory=list)
    
    token_count: int = 0
    shortlisted_count: int = 0
    scout_overlap_count: int = 0
    
    velocity_1h: int = 0
    last_token_at: Optional[datetime] = None
    
    is_active: bool = True
    is_trending: bool = False
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        from_attributes = True


class TokenCluster(BaseModel):
    """Mapping between a token and its cluster."""
    
    mint: str
    cluster_id: int
    similarity_score: float
    assigned_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        from_attributes = True


# ═══════════════════════════════════════════════════════════════════════════════
# ALERT MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class Alert(BaseModel):
    """An alert generated by the system."""
    
    id: Optional[int] = None
    alert_type: str  # token, cluster, scout, narrative
    reference_type: Optional[str] = None  # mint, cluster_id, wallet
    reference_id: Optional[str] = None
    
    score: Optional[int] = None
    title: Optional[str] = None
    message: Optional[str] = None
    metadata: dict = Field(default_factory=dict)
    
    sent_to_channel: bool = False
    channel_message_id: Optional[int] = None
    sent_to_users: List[int] = Field(default_factory=list)
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sent_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# ═══════════════════════════════════════════════════════════════════════════════
# HEURISTIC MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class Heuristic(BaseModel):
    """A configurable scoring heuristic."""
    
    id: Optional[int] = None
    name: str
    category: str
    description: Optional[str] = None
    weight: float = 1.0
    thresholds: dict
    enabled: bool = True
    
    class Config:
        from_attributes = True


class ShortlistResult(BaseModel):
    """Result of shortlist scoring for a token."""
    
    mint: str
    total_score: int
    is_shortlisted: bool
    is_rejected: bool = False
    rejection_reason: Optional[str] = None
    
    # Individual heuristic scores
    scores: dict = Field(default_factory=dict)
    
    # Summary data
    unique_buyers: int = 0
    buy_velocity: float = 0.0
    scout_count: int = 0
    deployer_status: str = "neutral"


# ═══════════════════════════════════════════════════════════════════════════════
# WEBSOCKET MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class WebSocketMessage(BaseModel):
    """A message received from Helius WebSocket."""
    
    jsonrpc: str = "2.0"
    method: Optional[str] = None
    params: Optional[dict] = None
    result: Optional[Any] = None
    id: Optional[int] = None


class LogsNotification(BaseModel):
    """Parsed logs notification from WebSocket."""
    
    signature: str
    logs: List[str]
    err: Optional[Any] = None
    
    @property
    def is_success(self) -> bool:
        return self.err is None


# ═══════════════════════════════════════════════════════════════════════════════
# API RESPONSE MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class PumpfunTokensResponse(BaseModel):
    """Response for listing Pump.fun tokens."""
    
    tokens: List[PumpfunToken]
    total: int
    page: int = 1
    page_size: int = 50


class ScoutsResponse(BaseModel):
    """Response for listing scout wallets."""
    
    scouts: List[WalletStats]
    total: int


class ClustersResponse(BaseModel):
    """Response for listing clusters."""
    
    clusters: List[Cluster]
    total: int


class AlertsResponse(BaseModel):
    """Response for listing alerts."""
    
    alerts: List[Alert]
    total: int
