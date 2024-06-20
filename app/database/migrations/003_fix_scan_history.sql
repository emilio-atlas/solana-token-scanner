-- Fix scan_history table to use BIGINT for Telegram IDs
-- Telegram user IDs can exceed 32-bit integer range

-- Drop the foreign key constraint first
ALTER TABLE scan_history DROP CONSTRAINT IF EXISTS scan_history_user_id_fkey;

-- Change user_id to BIGINT (stores Telegram ID directly)
ALTER TABLE scan_history ALTER COLUMN user_id TYPE BIGINT;

-- Rename for clarity
COMMENT ON COLUMN scan_history.user_id IS 'Telegram user ID (not the internal users.id)';
