"""
Health check endpoint.
"""

from fastapi import APIRouter


router = APIRouter()


@router.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Returns basic health status.
    """
    return {
        "status": "healthy",
        "service": "KeroSystems Scanner API",
        "version": "1.0.0",
    }
