"""
Scan endpoint for token analysis.
"""
# redeploy

from fastapi import APIRouter, HTTPException, Request

from app.models.responses import ScanResponse, APIResponse
from app.services.scan import ScanService
from app.core.exceptions import TokenNotFoundError, ProviderError, RateLimitError


router = APIRouter()


@router.get("/scan/{chain}/{address}", response_model=APIResponse[ScanResponse])
async def scan_token(
    chain: str,
    address: str,
    request: Request,
) -> APIResponse[ScanResponse]:
    """
    Scan a token and return analysis.
    
    Args:
        chain: Blockchain identifier (solana, ethereum, base, etc.)
        address: Token contract address
        
    Returns:
        Complete token analysis with scores
    """
    scan_service: ScanService = request.app.state.scan_service
    
    # Validate chain
    valid_chains = ["solana", "ethereum", "base", "arbitrum", "bsc", "polygon"]
    if chain.lower() not in valid_chains:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid chain. Must be one of: {', '.join(valid_chains)}"
        )
    
    try:
        result = await scan_service.scan(
            chain=chain.lower(),
            address=address,
        )
        
        return APIResponse(
            success=True,
            data=result,
        )
        
    except TokenNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Token not found on {chain}"
        )
    except RateLimitError:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before scanning again."
        )
    except ProviderError as e:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to fetch token data: {e.message}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )
