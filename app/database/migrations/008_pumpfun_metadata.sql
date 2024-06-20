-- ═══════════════════════════════════════════════════════════════════════════════
-- PUMP.FUN METADATA COLUMNS
-- Add metadata fields to pf_tokens for description, image, and social links
-- ═══════════════════════════════════════════════════════════════════════════════

-- Add metadata columns to pf_tokens
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS image_url TEXT;
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS twitter VARCHAR(255);
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS telegram VARCHAR(255);
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS website VARCHAR(255);
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS discord VARCHAR(255);
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS metadata_fetched BOOLEAN DEFAULT FALSE;
ALTER TABLE pf_tokens ADD COLUMN IF NOT EXISTS metadata_error VARCHAR(255);

-- Index for filtering tokens by social presence
CREATE INDEX IF NOT EXISTS idx_pf_tokens_has_socials 
ON pf_tokens ((twitter IS NOT NULL OR telegram IS NOT NULL OR website IS NOT NULL));

-- Index for metadata fetch status
CREATE INDEX IF NOT EXISTS idx_pf_tokens_metadata_fetched 
ON pf_tokens (metadata_fetched) WHERE metadata_fetched = FALSE;

-- Comment
COMMENT ON COLUMN pf_tokens.description IS 'Token description from metadata URI';
COMMENT ON COLUMN pf_tokens.image_url IS 'Token image URL from metadata URI';
COMMENT ON COLUMN pf_tokens.twitter IS 'Twitter/X link from metadata';
COMMENT ON COLUMN pf_tokens.telegram IS 'Telegram link from metadata';
COMMENT ON COLUMN pf_tokens.website IS 'Website URL from metadata';
COMMENT ON COLUMN pf_tokens.discord IS 'Discord link from metadata';
COMMENT ON COLUMN pf_tokens.metadata_fetched IS 'Whether metadata has been fetched from URI';
COMMENT ON COLUMN pf_tokens.metadata_error IS 'Error message if metadata fetch failed';
