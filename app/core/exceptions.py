"""
Custom exception types for the scanner.

Using specific exceptions makes error handling cleaner
and allows for appropriate responses to different failure modes.
"""


class ScannerException(Exception):
    """Base exception for all scanner errors."""
    
    def __init__(self, message: str, code: str | None = None):
        self.message = message
        self.code = code
        super().__init__(message)


class TokenNotFoundError(ScannerException):
    """Token does not exist or cannot be found."""
    
    def __init__(self, message: str = "Token not found"):
        super().__init__(message, code="TOKEN_NOT_FOUND")


class ProviderError(ScannerException):
    """External provider API error."""
    
    def __init__(self, message: str = "Provider error"):
        super().__init__(message, code="PROVIDER_ERROR")


class ScoringError(ScannerException):
    """Error during score calculation."""
    
    def __init__(self, message: str = "Scoring error"):
        super().__init__(message, code="SCORING_ERROR")


class DatabaseError(ScannerException):
    """Database operation error."""
    
    def __init__(self, message: str = "Database error"):
        super().__init__(message, code="DATABASE_ERROR")


class CacheError(ScannerException):
    """Cache operation error."""
    
    def __init__(self, message: str = "Cache error"):
        super().__init__(message, code="CACHE_ERROR")


class RateLimitError(ScannerException):
    """Rate limit exceeded."""
    
    def __init__(self, message: str = "Rate limit exceeded"):
        super().__init__(message, code="RATE_LIMIT")


class ValidationError(ScannerException):
    """Input validation error."""
    
    def __init__(self, message: str = "Validation error"):
        super().__init__(message, code="VALIDATION_ERROR")


class ChainNotSupportedError(ScannerException):
    """Requested blockchain is not supported."""
    
    def __init__(self, chain: str):
        super().__init__(f"Chain '{chain}' is not supported", code="CHAIN_NOT_SUPPORTED")


class WalletDecryptionError(ScannerException):
    """Failed to decrypt wallet private key."""
    
    def __init__(self, message: str = "Failed to decrypt wallet"):
        super().__init__(message, code="WALLET_DECRYPTION_ERROR")
