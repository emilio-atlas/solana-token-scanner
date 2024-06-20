-- Migration 010: Add encrypted private key storage for automatic trading
-- Allows bot to sign transactions on behalf of users

ALTER TABLE user_wallets 
ADD COLUMN IF NOT EXISTS encrypted_private_key TEXT,
ADD COLUMN IF NOT EXISTS encryption_password_hash VARCHAR(255); -- Optional: hash of user's trading password

-- Index for queries that need private keys
CREATE INDEX IF NOT EXISTS idx_user_wallets_has_private_key ON user_wallets(user_id) WHERE encrypted_private_key IS NOT NULL;

COMMENT ON COLUMN user_wallets.encrypted_private_key IS 'AES-256-GCM encrypted private key for automatic transaction signing';
COMMENT ON COLUMN user_wallets.encryption_password_hash IS 'Optional: hash of user password used for encryption (if password-based)';
