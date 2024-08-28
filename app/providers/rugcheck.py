"""
RugCheck API provider for LP lock verification.

RugCheck provides LP (Liquidity Pool) lock status that Birdeye doesn't have:
- Is liquidity locked?
- What percentage is locked?
- When does it unlock?
- Which locker platform was used?

API: https://api.rugcheck.xyz
Docs: https://api.rugcheck.xyz/swagger/index.html

NOTE: Public endpoints (GET) don't require authentication.
Auth is only needed for voting/verification (POST endpoints).
"""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

import aiohttp
from pydantic import BaseModel, Field
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.exceptions import ProviderError


logger = logging.getLogger(__name__)


# RugCheck API base URL
RUGCHECK_API_URL = "https://api.rugcheck.xyz/v1"


# ═══════════════════════════════════════════════════════════════════════════════
# RESPONSE MODELS
# ═══════════════════════════════════════════════════════════════════════════════


class LPLocker(BaseModel):
    """Individual LP locker/vault info."""
    
    type: str = Field(default="unknown", description="Locker type (e.g., raydium, streamflow)")
    programId: Optional[str] = Field(None, description="Locker program ID")
    tokenAccount: Optional[str] = Field(None, description="LP token account")
    owner: Optional[str] = Field(None, description="Lock owner")
    
    # Lock amounts
    uiAmount: Decimal = Field(default=Decimal("0"), description="Locked LP token amount")
    pctOfSupply: Decimal = Field(default=Decimal("0"), description="Percentage of LP supply locked")
    
    # Unlock timing
    unlockDate: Optional[datetime] = Field(None, description="When LP unlocks")
    
    @property
    def is_permanent(self) -> bool:
        """Check if lock is permanent (no unlock date or very far future)."""
        if not self.unlockDate:
            return True
        # Consider locks > 10 years as permanent
        years_until_unlock = (self.unlockDate - datetime.now()).days / 365
        return years_until_unlock > 10


class LPLockSummary(BaseModel):
    """Summary of all LP locks for a token."""
    
    total_locked_pct: Decimal = Field(
        default=Decimal("0"),
        description="Total percentage of LP locked across all lockers",
    )
    is_locked: bool = Field(default=False, description="Whether any LP is locked")
    
    # Breakdown by locker
    lockers: list[LPLocker] = Field(
        default_factory=list,
        description="Individual locker details",
    )
    
    # Convenience fields
    primary_locker: Optional[str] = Field(None, description="Main locker platform used")
    earliest_unlock: Optional[datetime] = Field(None, description="Soonest unlock date")
    days_until_unlock: Optional[int] = Field(None, description="Days until earliest unlock")


class RugCheckReport(BaseModel):
    """Simplified RugCheck report - focused on what Birdeye doesn't provide."""
    
    # Risk info (RugCheck's own scoring)
    risk_score: int = Field(default=0, description="RugCheck risk score (lower = safer)")
    risk_level: str = Field(default="unknown", description="Risk level: Good, Warn, Bad")
    risks: list[str] = Field(default_factory=list, description="Risk warnings")
    
    # LP Lock (THE MAIN VALUE)
    lp_lock: LPLockSummary = Field(
        default_factory=LPLockSummary,
        description="LP lock information",
    )
    
    # Insider detection
    has_insider_networks: bool = Field(
        default=False,
        description="Whether insider networks were detected",
    )
    
    # Creator info
    creator_sold: bool = Field(default=False, description="Whether creator sold tokens")


# ═══════════════════════════════════════════════════════════════════════════════
# PROVIDER CLASS
# ═══════════════════════════════════════════════════════════════════════════════


class RugCheckProvider:
    """
    RugCheck API provider - focused on LP lock info.
    
    Public endpoints don't require authentication.
    We only use GET endpoints which are rate-limited but free.
    
    Key endpoints:
    - GET /v1/tokens/{id}/lockers - LP vault/locker info (THE MAIN ONE)
    - GET /v1/tokens/{id}/report/summary - Quick risk summary
    - GET /v1/tokens/{id}/report - Full report
    """

    def __init__(self, timeout: int = 15):
        """
        Initialize RugCheck provider.
        
        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.base_url = RUGCHECK_API_URL
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "KeroScanner/1.0",
                },
            )
        return self._session
    
    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
    
    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=5),
        reraise=True,
    )
    async def _request(self, endpoint: str) -> dict[str, Any]:
        """
        Make GET request to RugCheck API.
        
        Args:
            endpoint: API endpoint path (e.g., /tokens/xxx/lockers)
            
        Returns:
            JSON response data
        """
        session = await self._get_session()
        url = f"{self.base_url}{endpoint}"
        
        try:
            async with session.get(url) as response:
                if response.status == 429:
                    logger.warning("RugCheck rate limit hit")
                    return {}
                if response.status == 404:
                    return {}  # Token not found
                if response.status != 200:
                    logger.debug(f"RugCheck returned {response.status}")
                    return {}
                
                return await response.json()
                
        except aiohttp.ClientError as e:
            logger.warning(f"RugCheck request failed: {e}")
            return {}
    
    # ═══════════════════════════════════════════════════════════════════════════════
    # PUBLIC METHODS
    # ═══════════════════════════════════════════════════════════════════════════════
    
    async def get_lp_lockers(self, token_address: str) -> LPLockSummary:
        """
        Get LP lock/vault information for a token.
        
        This is the PRIMARY endpoint - shows LP lock status that Birdeye doesn't have.
        
        Args:
            token_address: Solana token mint address
            
        Returns:
            LPLockSummary with lock details
        """
        data = await self._request(f"/tokens/{token_address}/lockers")
        
        if not data:
            return LPLockSummary()
        
        lockers = []
        total_pct = Decimal("0")
        earliest_unlock: Optional[datetime] = None
        primary_type: Optional[str] = None
        
        # Parse locker list
        locker_list = data.get("lockers", []) or []
        
        for item in locker_list:
            try:
                # Parse unlock date
                unlock_ts = item.get("unlockDate")
                unlock_date = None
                if unlock_ts and isinstance(unlock_ts, (int, float)):
                    unlock_date = datetime.fromtimestamp(unlock_ts)
                
                pct = Decimal(str(item.get("pctOfSupply", 0) or 0))
                locker_type = item.get("type", "unknown")
                
                locker = LPLocker(
                    type=locker_type,
                    programId=item.get("programId"),
                    tokenAccount=item.get("tokenAccount"),
                    owner=item.get("owner"),
                    uiAmount=Decimal(str(item.get("uiAmount", 0) or 0)),
                    pctOfSupply=pct,
                    unlockDate=unlock_date,
                )
                lockers.append(locker)
                
                total_pct += pct
                
                # Track primary locker (largest)
                if primary_type is None or pct > Decimal("0"):
                    primary_type = locker_type
                
                # Track earliest unlock
                if unlock_date:
                    if earliest_unlock is None or unlock_date < earliest_unlock:
                        earliest_unlock = unlock_date
                        
            except Exception as e:
                logger.debug(f"Failed to parse locker: {e}")
                continue
        
        # Calculate days until unlock
        days_until = None
        if earliest_unlock:
            delta = earliest_unlock - datetime.now()
            days_until = max(0, delta.days)
        
        return LPLockSummary(
            total_locked_pct=min(total_pct, Decimal("100")),
            is_locked=total_pct > 0,
            lockers=lockers,
            primary_locker=primary_type,
            earliest_unlock=earliest_unlock,
            days_until_unlock=days_until,
        )
    
    async def get_report_summary(self, token_address: str) -> RugCheckReport:
        """
        Get quick risk summary for a token.
        
        Lighter weight than full report.
        
        Args:
            token_address: Solana token mint address
            
        Returns:
            RugCheckReport with risk info and LP lock status
        """
        # Fetch both endpoints in parallel
        import asyncio
        
        report_data, lockers = await asyncio.gather(
            self._request(f"/tokens/{token_address}/report/summary"),
            self.get_lp_lockers(token_address),
            return_exceptions=True,
        )
        
        # Handle errors
        if isinstance(report_data, Exception):
            report_data = {}
        if isinstance(lockers, Exception):
            lockers = LPLockSummary()
        
        if not report_data:
            return RugCheckReport(lp_lock=lockers)
        
        # Parse risk info
        score = report_data.get("score", 0) or 0
        
        # RugCheck score: lower = safer (opposite of ours)
        # They use: 0-100 where lower is better
        risks = []
        risk_list = report_data.get("risks", []) or []
        for r in risk_list:
            name = r.get("name") or r.get("description") or ""
            if name:
                risks.append(name)
        
        # Determine risk level
        if score <= 100:
            risk_level = "Good"
        elif score <= 500:
            risk_level = "Warn"
        else:
            risk_level = "Bad"
        
        return RugCheckReport(
            risk_score=score,
            risk_level=risk_level,
            risks=risks,
            lp_lock=lockers,
            has_insider_networks=report_data.get("insiderNetworks", False) or False,
            creator_sold="creator" in str(risks).lower() and "sold" in str(risks).lower(),
        )
