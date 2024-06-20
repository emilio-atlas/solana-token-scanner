-- ═══════════════════════════════════════════════════════════════════════════════
-- MIGRATION 006: Internal Heat (scan_count + last_scan_at for trending)
-- ═══════════════════════════════════════════════════════════════════════════════
--
-- Tracks how many times users scan or interact with a token ("Internal Heat").
-- trending_tokens already has last_scan_at; we add all-time scan_count.
-- Optimized for high-frequency updates (single atomic upsert).
--
-- Run after 005_quick_scan_setting.sql
-- ═══════════════════════════════════════════════════════════════════════════════

-- Add all-time scan count to trending_tokens (last_scan_at already exists)
ALTER TABLE trending_tokens
ADD COLUMN IF NOT EXISTS scan_count INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN trending_tokens.scan_count IS 'Total scans + token-related button clicks (internal heat)';

-- Index for ordering by heat (optional, for "hottest" queries)
CREATE INDEX IF NOT EXISTS idx_trending_scan_count ON trending_tokens(scan_count DESC);

-- ═══════════════════════════════════════════════════════════════════════════════
-- OPTIONAL: PostgreSQL function for atomic increment (single round-trip)
-- Use from app via: SELECT * FROM increment_token_scan($1, $2);
-- ═══════════════════════════════════════════════════════════════════════════════
CREATE OR REPLACE FUNCTION increment_token_scan(
    p_chain TEXT,
    p_token_address TEXT,
    p_token_name TEXT DEFAULT NULL,
    p_token_symbol TEXT DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO trending_tokens (
        chain,
        token_address,
        token_name,
        token_symbol,
        scan_count,
        last_scan_at,
        updated_at
    )
    VALUES (
        p_chain,
        p_token_address,
        p_token_name,
        p_token_symbol,
        1,
        NOW(),
        NOW()
    )
    ON CONFLICT (chain, token_address)
    DO UPDATE SET
        scan_count = trending_tokens.scan_count + 1,
        last_scan_at = NOW(),
        updated_at = NOW(),
        token_name = COALESCE(EXCLUDED.token_name, trending_tokens.token_name),
        token_symbol = COALESCE(EXCLUDED.token_symbol, trending_tokens.token_symbol);
END;
$$;

COMMENT ON FUNCTION increment_token_scan(TEXT, TEXT, TEXT, TEXT) IS
'Atomic increment of token scan/click count (internal heat). Call on every scan or token-related button click.';
