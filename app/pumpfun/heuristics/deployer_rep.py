"""
Deployer Reputation Heuristic.

Scores tokens based on the reputation of the deployer/creator.

Thresholds configurable via env vars (PUMPFUN_DEPLOYER_SPAM_PENALTY, etc.)
"""

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


class DeployerReputationHeuristic(BaseHeuristic):
    """
    Evaluates the reputation of the token's deployer.
    
    Scoring (default, all configurable):
    - Deployer blacklisted: HARD REJECT
    - Deployer spam (>= 10 deploys/day): -5 points
    - Deployer whitelisted: +3 points
    
    The blacklist check results in immediate rejection of the token.
    """
    
    @property
    def name(self) -> str:
        return "deployer_reputation"
    
    @property
    def category(self) -> str:
        return "deployer"
    
    @property
    def description(self) -> str:
        return "Evaluates deployer reputation and spam behavior"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate deployer reputation for a token."""
        
        settings = get_pumpfun_settings()
        
        # Check blacklist first - this is a hard reject
        if context.deployer_is_blacklisted:
            return self._result(
                points=0,
                is_reject=True,
                rejection_reason="Deployer is blacklisted",
                deployer=context.token.creator[:16] + "...",
            )
        
        total_points = 0
        reasons = []
        
        # Check whitelist
        if context.deployer_is_whitelisted:
            total_points += settings.deployer_whitelist_bonus
            reasons.append(f"deployer whitelisted: +{settings.deployer_whitelist_bonus}")
        
        # Check spam behavior
        deploys_24h = context.deployer_deploys_24h
        if deploys_24h >= settings.deployer_spam_threshold:
            total_points += settings.deployer_spam_penalty
            reasons.append(f"deployer spam ({deploys_24h} deploys/24h): {settings.deployer_spam_penalty}")
        
        return self._result(
            points=total_points,
            deployer=context.token.creator[:16] + "...",
            deploys_24h=deploys_24h,
            is_whitelisted=context.deployer_is_whitelisted,
            reasons=reasons,
        )
