"""
Wallet encryption utilities using AES-256-GCM.

For automatic trading in groups, we use master key + user ID for encryption
(no password needed). Users can optionally set a password for better security.
"""
import os
import base64
import hashlib
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.backends import default_backend

from app.core.exceptions import WalletDecryptionError


class WalletCrypto:
    """Handles wallet private key encryption/decryption."""
    
    # Security parameters
    SALT_LENGTH = 16
    NONCE_LENGTH = 12
    KEY_LENGTH = 32  # 256 bits
    ITERATIONS = 480000  # OWASP recommendation for PBKDF2-SHA256
    
    def __init__(self, master_key: str):
        """
        Initialize with master encryption key.
        
        Args:
            master_key: Application master key from environment
        """
        if not master_key:
            raise ValueError("Master key is required for wallet encryption")
        self.master_key = master_key.encode()
    
    def _derive_key(self, user_id: int, password: Optional[str] = None, salt: bytes = None) -> tuple[bytes, bytes]:
        """
        Derive encryption key from user ID and optional password.
        
        For automatic trading (no password), uses master key + user ID.
        For password-based (more secure), uses master key + user ID + password.
        """
        if salt is None:
            salt = os.urandom(self.SALT_LENGTH)
        
        # Combine: master key + user ID + optional password
        combined = self.master_key + str(user_id).encode()
        if password:
            combined += password.encode()
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=self.KEY_LENGTH,
            salt=salt,
            iterations=self.ITERATIONS,
            backend=default_backend()
        )
        return kdf.derive(combined), salt
    
    def encrypt(self, private_key: str, user_id: int, password: Optional[str] = None) -> str:
        """
        Encrypt a private key for a user.
        
        Args:
            private_key: The private key to encrypt (base58 encoded)
            user_id: User ID (Telegram user ID or database user ID)
            password: Optional password for additional security
            
        Returns:
            Base64-encoded encrypted blob (salt + nonce + ciphertext)
        """
        # Derive key from user ID + optional password
        key, salt = self._derive_key(user_id, password)
        
        # Generate random nonce
        nonce = os.urandom(self.NONCE_LENGTH)
        
        # Encrypt using AES-GCM
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, private_key.encode(), None)
        
        # Combine: salt + nonce + ciphertext
        encrypted_blob = salt + nonce + ciphertext
        
        return base64.b64encode(encrypted_blob).decode()
    
    def decrypt(self, encrypted_blob: str, user_id: int, password: Optional[str] = None) -> str:
        """
        Decrypt a private key for a user.
        
        Args:
            encrypted_blob: Base64-encoded encrypted data
            user_id: User ID
            password: Optional password (must match encryption password)
            
        Returns:
            Decrypted private key (base58 encoded)
            
        Raises:
            WalletDecryptionError: If decryption fails
        """
        try:
            # Decode the blob
            data = base64.b64decode(encrypted_blob)
            
            # Extract components
            salt = data[:self.SALT_LENGTH]
            nonce = data[self.SALT_LENGTH:self.SALT_LENGTH + self.NONCE_LENGTH]
            ciphertext = data[self.SALT_LENGTH + self.NONCE_LENGTH:]
            
            # Derive key from user ID + optional password
            key, _ = self._derive_key(user_id, password, salt)
            
            # Decrypt using AES-GCM
            aesgcm = AESGCM(key)
            plaintext = aesgcm.decrypt(nonce, ciphertext, None)
            
            return plaintext.decode()
            
        except Exception as e:
            raise WalletDecryptionError(f"Failed to decrypt wallet: {str(e)}")
    
    @staticmethod
    def generate_wallet_id(public_key: str) -> str:
        """Generate a unique wallet ID from public key."""
        return hashlib.sha256(public_key.encode()).hexdigest()[:16]
