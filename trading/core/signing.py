"""
Sign Jupiter swap transaction with solders.

Decode base64 -> VersionedTransaction, sign message with keypair, return populated signed tx.
"""

import base64
import logging

from solders.keypair import Keypair
from solders.message import to_bytes_versioned
from solders.transaction import VersionedTransaction

from trading.core.exceptions import TradeExecutionError

logger = logging.getLogger(__name__)


def sign_swap_transaction(base64_swap_tx: str, keypair: Keypair) -> VersionedTransaction:
    """
    Decode base64 swap transaction from Jupiter, sign with keypair, return signed VersionedTransaction.
    """
    try:
        tx_bytes = base64.b64decode(base64_swap_tx)
        transaction = VersionedTransaction.from_bytes(tx_bytes)
        message = transaction.message
        message_bytes = to_bytes_versioned(message)
        signature = keypair.sign_message(message_bytes)
        signed_tx = VersionedTransaction.populate(message, [signature])
        return signed_tx
    except Exception as e:
        logger.exception("sign_swap_transaction failed")
        raise TradeExecutionError(f"Signing failed: {e}") from e
