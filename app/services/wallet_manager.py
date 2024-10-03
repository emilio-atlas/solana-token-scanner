"""
Wallet management service for linking and managing user wallets.
"""

import hashlib
import logging
import secrets
from typing import Optional

from solders.keypair import Keypair

from app.database.connection import DatabasePool
from app.security.crypto import WalletCrypto
from app.core.exceptions import WalletDecryptionError

logger = logging.getLogger(__name__)


class WalletManager:
    """Manage user wallet linking and verification."""
    
    def __init__(self, db: DatabasePool, crypto: Optional[WalletCrypto] = None):
        self.db = db
        self.crypto = crypto
    
    async def link_wallet(
        self,
        user_id: int,
        wallet_address: str,
        chain: str = "solana",
        label: Optional[str] = None,
        private_key: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict:
        """
        Link a wallet to a user. If private_key is provided, encrypts and stores it.
        
        Args:
            user_id: Database user ID
            wallet_address: Public wallet address
            chain: Blockchain (default: solana)
            label: Optional wallet label
            private_key: Optional private key to encrypt and store (for automatic trading)
            password: Optional password for encryption (if None, uses user_id-based encryption)
        
        Returns:
            dict with wallet_id, verification_token, and status
        """
        # Generate verification token
        verification_token = secrets.token_urlsafe(32)
        
        # Encrypt private key if provided
        encrypted_private_key = None
        if private_key and self.crypto:
            try:
                encrypted_private_key = self.crypto.encrypt(private_key, user_id, password)
                logger.info(f"✅ Encrypted private key for wallet {wallet_address[:8]}... (length: {len(encrypted_private_key) if encrypted_private_key else 0})")
            except Exception as e:
                logger.error(f"❌ Failed to encrypt private key: {e}", exc_info=True)
                raise ValueError(f"Failed to encrypt private key: {e}")
        elif private_key and not self.crypto:
            error_msg = (
                "❌ CRITICAL: Cannot store private key - encryption service not available!\n\n"
                "The bot cannot store your private key securely because WALLET_ENCRYPTION_KEY is not configured.\n\n"
                "To fix this:\n"
                "1. Set WALLET_ENCRYPTION_KEY in your .env file (or Railway environment variables)\n"
                "2. Generate a secure key with: python -c 'import secrets; print(secrets.token_urlsafe(32))'\n"
                "3. Restart the bot\n\n"
                "Without this key, wallets cannot be used for automatic trading."
            )
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # Check if wallet already exists for this user
        existing = await self.db.fetchrow(
            """
            SELECT id, verification_status FROM user_wallets
            WHERE user_id = $1 AND wallet_address = $2 AND chain = $3
            """,
            user_id,
            wallet_address.lower(),
            chain.lower(),
        )
        
        if existing:
            # Update existing wallet (update private key if provided)
            if encrypted_private_key:
                await self.db.execute(
                    """
                    UPDATE user_wallets
                    SET verification_token = $1,
                        verification_status = 'pending',
                        label = COALESCE($2, label),
                        encrypted_private_key = $3,
                        is_active = true
                    WHERE id = $4
                    """,
                    verification_token,
                    label,
                    encrypted_private_key,
                    existing["id"],
                )
                logger.info(f"✅ Updated wallet {existing['id']} with encrypted_private_key (user_id={user_id}, address={wallet_address[:8]}...)")
            else:
                await self.db.execute(
                    """
                    UPDATE user_wallets
                    SET verification_token = $1,
                        verification_status = 'pending',
                        label = COALESCE($2, label),
                        is_active = true
                    WHERE id = $3
                    """,
                    verification_token,
                    label,
                    existing["id"],
                )
            wallet_id = existing["id"]
        else:
            # Check if this is the first wallet (make it default)
            first_wallet = await self.db.fetchval(
                "SELECT COUNT(*) FROM user_wallets WHERE user_id = $1",
                user_id,
            )
            is_default = first_wallet == 0
            
            # Insert new wallet
            wallet_id = await self.db.fetchval(
                """
                INSERT INTO user_wallets
                (user_id, wallet_address, chain, label, verification_token, is_default, encrypted_private_key)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                user_id,
                wallet_address.lower(),
                chain.lower(),
                label,
                verification_token,
                is_default,
                encrypted_private_key,
            )
            logger.info(f"✅ Wallet {wallet_id} stored with encrypted_private_key={'YES' if encrypted_private_key else 'NO'} (user_id={user_id}, address={wallet_address[:8]}...)")
        
        return {
            "wallet_id": wallet_id,
            "verification_token": verification_token,
            "status": "pending",
        }
    
    async def get_keypair(self, user_id: int, wallet_id: int, password: Optional[str] = None) -> Keypair:
        """
        Get decrypted keypair for signing transactions.
        
        Args:
            user_id: Database user ID
            wallet_id: Wallet ID
            password: Optional password (if wallet was encrypted with password)
        
        Returns:
            Solders Keypair for signing
        
        Raises:
            ValueError: If wallet not found or no private key stored
            WalletDecryptionError: If decryption fails
        """
        if not self.crypto:
            raise ValueError("Crypto not initialized - cannot decrypt private keys")
        
        wallet = await self.db.fetchrow(
            """
            SELECT id, encrypted_private_key, wallet_address
            FROM user_wallets
            WHERE id = $1 AND user_id = $2 AND is_active = true
            """,
            wallet_id,
            user_id,
        )
        
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} not found for user {user_id}")
        
        if not wallet["encrypted_private_key"]:
            raise ValueError(f"Wallet {wallet_id} has no stored private key - cannot sign transactions")
        
        try:
            # Decrypt private key
            private_key = self.crypto.decrypt(wallet["encrypted_private_key"], user_id, password)
            
            # Create keypair
            return Keypair.from_base58_string(private_key)
        except Exception as e:
            logger.error(f"Failed to decrypt wallet {wallet_id}: {e}")
            raise WalletDecryptionError(f"Failed to decrypt wallet: {e}")
    
    async def verify_wallet_ownership(
        self,
        user_id: int,
        wallet_address: str,
        verification_token: str,
    ) -> bool:
        """
        Verify wallet ownership by checking if user signed a message with the token.
        
        For now, this is a placeholder. In production, you'd:
        1. Generate a message: "KeroSystems verification: {token}"
        2. User signs message with wallet
        3. Verify signature on-chain
        
        Returns:
            True if verified
        """
        wallet = await self.db.fetchrow(
            """
            SELECT id, verification_token FROM user_wallets
            WHERE user_id = $1 AND wallet_address = $2 AND verification_token = $3
            """,
            user_id,
            wallet_address.lower(),
            verification_token,
        )
        
        if not wallet:
            return False
        
        # TODO: Verify signature on-chain
        # For now, mark as verified (in production, verify signature first)
        await self.db.execute(
            """
            UPDATE user_wallets
            SET verification_status = 'verified',
                verified_at = NOW()
            WHERE id = $1
            """,
            wallet["id"],
        )
        
        return True
    
    async def get_user_wallets(self, user_id: int) -> list[dict]:
        """Get all wallets for a user."""
        rows = await self.db.fetch(
            """
            SELECT id, wallet_address, chain, label, verification_status,
                   is_default, is_active, created_at, last_used_at
            FROM user_wallets
            WHERE user_id = $1 AND is_active = true
            ORDER BY is_default DESC, created_at DESC
            """,
            user_id,
        )
        
        return [dict(row) for row in rows]
    
    async def get_default_wallet(self, user_id: int) -> Optional[dict]:
        """Get user's default wallet."""
        row = await self.db.fetchrow(
            """
            SELECT id, wallet_address, chain, label, verification_status, encrypted_private_key IS NOT NULL as has_private_key
            FROM user_wallets
            WHERE user_id = $1 AND is_default = true AND is_active = true
            """,
            user_id,
        )
        
        if row:
            result = dict(row)
            # Don't expose encrypted_private_key in response
            result.pop("encrypted_private_key", None)
            return result
        return None
    
    async def set_default_wallet(self, user_id: int, wallet_id: int) -> bool:
        """Set a wallet as default."""
        # First, unset all defaults for this user
        await self.db.execute(
            "UPDATE user_wallets SET is_default = false WHERE user_id = $1",
            user_id,
        )
        
        # Set new default
        result = await self.db.execute(
            """
            UPDATE user_wallets
            SET is_default = true
            WHERE id = $1 AND user_id = $2 AND is_active = true
            """,
            wallet_id,
            user_id,
        )
        
        return "UPDATE 1" in result
    
    async def unlink_wallet(self, user_id: int, wallet_id: int) -> bool:
        """Unlink (deactivate) a wallet."""
        result = await self.db.execute(
            """
            UPDATE user_wallets
            SET is_active = false, is_default = false
            WHERE id = $1 AND user_id = $2
            """,
            wallet_id,
            user_id,
        )
        
        # If this was the default, set another wallet as default
        if "UPDATE 1" in result:
            first_active = await self.db.fetchval(
                """
                SELECT id FROM user_wallets
                WHERE user_id = $1 AND is_active = true
                ORDER BY created_at ASC
                LIMIT 1
                """,
                user_id,
            )
            
            if first_active:
                await self.db.execute(
                    "UPDATE user_wallets SET is_default = true WHERE id = $1",
                    first_active,
                )
        
        return "UPDATE 1" in result
    
    async def update_wallet_last_used(self, wallet_id: int) -> None:
        """Update last_used_at timestamp."""
        await self.db.execute(
            "UPDATE user_wallets SET last_used_at = NOW() WHERE id = $1",
            wallet_id,
        )
