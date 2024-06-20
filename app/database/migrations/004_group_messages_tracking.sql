-- ═══════════════════════════════════════════════════════════════════════════════
-- MIGRATION 004: Group Messages Tracking
-- ═══════════════════════════════════════════════════════════════════════════════
-- 
-- Adds detailed message tracking for groups:
--   - Track all messages in groups
--   - Track addresses found in messages
--   - Track scans performed
--   - Enable analytics and statistics
-- ═══════════════════════════════════════════════════════════════════════════════

-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUP MESSAGES TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks all messages in groups for analytics.

CREATE TABLE IF NOT EXISTS group_messages (
    id SERIAL PRIMARY KEY,
    
    -- Group reference
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    
    -- Message identifiers
    telegram_message_id INTEGER NOT NULL,
    
    -- User who sent the message
    user_id INTEGER REFERENCES users(id),
    
    -- Message metadata
    message_type VARCHAR(50) DEFAULT 'text',  -- text, photo, document, etc.
    has_address BOOLEAN DEFAULT false,        -- Contains token/wallet address
    address VARCHAR(255),                      -- The address if found
    scan_performed BOOLEAN DEFAULT false,     -- Bot performed a scan
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    
    -- Unique constraint: one record per message per group
    UNIQUE(group_id, telegram_message_id)
);

-- Indexes for analytics queries
CREATE INDEX IF NOT EXISTS idx_group_messages_group ON group_messages(group_id);
CREATE INDEX IF NOT EXISTS idx_group_messages_user ON group_messages(user_id);
CREATE INDEX IF NOT EXISTS idx_group_messages_created ON group_messages(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_group_messages_address ON group_messages(address) WHERE address IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_group_messages_scan ON group_messages(scan_performed) WHERE scan_performed = true;

-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUP ACTIVITY VIEW
-- ═══════════════════════════════════════════════════════════════════════════════
-- View for quick group activity stats.

CREATE OR REPLACE VIEW v_group_activity AS
SELECT 
    g.id,
    g.telegram_id,
    g.title,
    g.username,
    g.group_type,
    g.member_count,
    g.total_scans,
    g.is_active,
    g.last_activity_at,
    COUNT(DISTINCT gm.id) FILTER (WHERE gm.created_at >= NOW() - INTERVAL '24 hours') as messages_24h,
    COUNT(DISTINCT gm.id) FILTER (WHERE gm.created_at >= NOW() - INTERVAL '7 days') as messages_7d,
    COUNT(DISTINCT gm.user_id) FILTER (WHERE gm.created_at >= NOW() - INTERVAL '7 days') as active_users_7d,
    COUNT(DISTINCT gm.id) FILTER (WHERE gm.scan_performed = true AND gm.created_at >= NOW() - INTERVAL '7 days') as scans_7d
FROM groups g
LEFT JOIN group_messages gm ON g.id = gm.group_id
GROUP BY g.id, g.telegram_id, g.title, g.username, g.group_type, 
         g.member_count, g.total_scans, g.is_active, g.last_activity_at;
