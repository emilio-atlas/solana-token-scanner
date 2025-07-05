"""
Trading-specific exceptions.
"""


class TradingError(Exception):
    """Base for trading errors."""


class RpcError(TradingError):
    """RPC (Helius) request or response error."""


class WalletNotFoundError(TradingError):
    """Wallet not found (by id or telegram link)."""


class QuoteError(TradingError):
    """Jupiter quote failed or invalid."""


class SwapBuildError(TradingError):
    """Jupiter swap transaction build failed."""


class TradeExecutionError(TradingError):
    """Transaction submit or confirm failed."""


class InsufficientBalanceError(TradingError):
    """Insufficient SOL or token balance."""


class ConfigurationError(TradingError):
    """Missing or invalid config (e.g. no HELIUS URL)."""
