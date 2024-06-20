-- ═══════════════════════════════════════════════════════════════════════════════
-- MIGRATION 002: Groups, KOLs, Token Calls, and Notification Infrastructure
-- ═══════════════════════════════════════════════════════════════════════════════
--
-- This migration adds support for:
--   1. Group management with per-group settings
--   2. KOL (Key Opinion Leader) tracking
--   3. Token call tracking (when KOLs promote tokens)
--   4. Group notification preferences
--
-- Run this after 001_initial.sql
-- ═══════════════════════════════════════════════════════════════════════════════


-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUPS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks Telegram groups/channels where the bot is added.
-- Each group can have custom settings configured by admins.

CREATE TABLE IF NOT EXISTS groups (
    id SERIAL PRIMARY KEY,
    
    -- Telegram identifiers
    telegram_id BIGINT UNIQUE NOT NULL,          -- Telegram chat ID (negative for groups)
    title VARCHAR(255),                           -- Group title
    username VARCHAR(255),                        -- @username if public
    group_type VARCHAR(50) DEFAULT 'group',       -- group, supergroup, channel
    
    -- Status
    is_active BOOLEAN DEFAULT true,               -- Bot is active in this group
    is_premium BOOLEAN DEFAULT false,             -- Premium group (paid features)
    
    -- Statistics
    member_count INTEGER DEFAULT 0,
    total_scans INTEGER DEFAULT 0,
    
    -- Who added the bot
    added_by_user_id INTEGER REFERENCES users(id),
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_activity_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for group lookups
CREATE INDEX IF NOT EXISTS idx_groups_telegram_id ON groups(telegram_id);
CREATE INDEX IF NOT EXISTS idx_groups_active ON groups(is_active);


-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUP ADMINS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks which users are admins for which groups.
-- Admins can configure group settings.

CREATE TABLE IF NOT EXISTS group_admins (
    id SERIAL PRIMARY KEY,
    
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Permission level
    role VARCHAR(50) DEFAULT 'admin',             -- owner, admin, moderator
    
    -- What they can configure
    can_edit_settings BOOLEAN DEFAULT true,
    can_manage_notifications BOOLEAN DEFAULT true,
    can_manage_kols BOOLEAN DEFAULT true,
    
    -- Timestamps
    granted_at TIMESTAMP DEFAULT NOW(),
    granted_by INTEGER REFERENCES users(id),
    
    -- Unique constraint: one role per user per group
    UNIQUE(group_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_group_admins_group ON group_admins(group_id);
CREATE INDEX IF NOT EXISTS idx_group_admins_user ON group_admins(user_id);


-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUP SETTINGS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Per-group configurable settings.
-- Admins can customize bot behavior for their group.

CREATE TABLE IF NOT EXISTS group_settings (
    id SERIAL PRIMARY KEY,
    
    group_id INTEGER UNIQUE NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    
    -- ─────────────────────────────────────────────────────────────────────────
    -- SCAN SETTINGS
    -- ─────────────────────────────────────────────────────────────────────────
    auto_scan_enabled BOOLEAN DEFAULT true,       -- Auto-scan pasted addresses
    min_score_to_show INTEGER DEFAULT 0,          -- Hide tokens below this score
    show_warnings BOOLEAN DEFAULT true,           -- Show red flag warnings
    compact_mode BOOLEAN DEFAULT false,           -- Use compact message format
    
    -- ─────────────────────────────────────────────────────────────────────────
    -- NOTIFICATION SETTINGS
    -- ─────────────────────────────────────────────────────────────────────────
    
    -- Trending notifications
    trending_enabled BOOLEAN DEFAULT false,       -- Send trending alerts
    trending_min_scans INTEGER DEFAULT 10,        -- Min scans to trigger trending
    trending_chains TEXT DEFAULT '["solana"]',    -- JSON array of chains to track
    
    -- KOL call notifications
    kol_calls_enabled BOOLEAN DEFAULT false,      -- Alert when tracked KOLs call
    kol_min_followers INTEGER DEFAULT 10000,      -- Min followers for KOL alerts
    
    -- Smart money notifications
    smart_money_enabled BOOLEAN DEFAULT false,    -- Alert on smart money moves
    smart_money_min_wallets INTEGER DEFAULT 3,    -- Min smart wallets to alert
    
    -- New token notifications
    new_tokens_enabled BOOLEAN DEFAULT false,     -- Alert on new token launches
    new_tokens_min_liquidity INTEGER DEFAULT 10000, -- Min liquidity to alert
    
    -- ─────────────────────────────────────────────────────────────────────────
    -- FILTER SETTINGS
    -- ─────────────────────────────────────────────────────────────────────────
    allowed_chains TEXT DEFAULT '["solana"]',     -- JSON array of allowed chains
    blocked_tokens TEXT DEFAULT '[]',             -- JSON array of blocked addresses
    
    -- ─────────────────────────────────────────────────────────────────────────
    -- RATE LIMITING
    -- ─────────────────────────────────────────────────────────────────────────
    max_scans_per_hour INTEGER DEFAULT 60,        -- Rate limit scans
    max_notifications_per_hour INTEGER DEFAULT 10, -- Rate limit notifications
    cooldown_seconds INTEGER DEFAULT 5,           -- Min seconds between scans
    
    -- Timestamps
    updated_at TIMESTAMP DEFAULT NOW(),
    updated_by INTEGER REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_group_settings_group ON group_settings(group_id);


-- ═══════════════════════════════════════════════════════════════════════════════
-- KOLS TABLE (Key Opinion Leaders)
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks known influencers/callers.
-- Can be tracked by wallet address and/or X (Twitter) handle.

CREATE TABLE IF NOT EXISTS kols (
    id SERIAL PRIMARY KEY,
    
    -- Identity
    name VARCHAR(255) NOT NULL,                   -- Display name
    x_handle VARCHAR(255),                        -- Twitter/X handle (without @)
    x_user_id VARCHAR(255),                       -- Twitter/X numeric user ID
    telegram_handle VARCHAR(255),                 -- Telegram @username
    telegram_user_id BIGINT,                      -- Telegram user ID
    
    -- Wallets (can have multiple)
    wallets TEXT DEFAULT '[]',                    -- JSON array of wallet addresses
    primary_wallet VARCHAR(64),                   -- Main wallet for tracking
    
    -- Metrics
    followers_count INTEGER DEFAULT 0,            -- X followers
    subscribers_count INTEGER DEFAULT 0,          -- Telegram subscribers
    
    -- Performance tracking
    total_calls INTEGER DEFAULT 0,                -- Total token calls
    successful_calls INTEGER DEFAULT 0,           -- Calls that hit 2x+
    avg_call_return DECIMAL(10,2) DEFAULT 0,      -- Average return on calls
    win_rate DECIMAL(5,2) DEFAULT 0,              -- Win rate percentage
    
    -- Trust/reputation
    tier VARCHAR(50) DEFAULT 'unverified',        -- whale, alpha, degen, unverified
    is_verified BOOLEAN DEFAULT false,            -- Manually verified
    is_active BOOLEAN DEFAULT true,               -- Still actively calling
    
    -- Notes
    notes TEXT,                                   -- Admin notes
    tags TEXT DEFAULT '[]',                       -- JSON array of tags
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_call_at TIMESTAMP                        -- Last token call
);

-- Indexes for KOL lookups
CREATE INDEX IF NOT EXISTS idx_kols_x_handle ON kols(x_handle);
CREATE INDEX IF NOT EXISTS idx_kols_telegram_handle ON kols(telegram_handle);
CREATE INDEX IF NOT EXISTS idx_kols_primary_wallet ON kols(primary_wallet);
CREATE INDEX IF NOT EXISTS idx_kols_tier ON kols(tier);
CREATE INDEX IF NOT EXISTS idx_kols_active ON kols(is_active);


-- ═══════════════════════════════════════════════════════════════════════════════
-- GROUP KOL SUBSCRIPTIONS
-- ═══════════════════════════════════════════════════════════════════════════════
-- Which groups are tracking which KOLs.
-- Allows groups to subscribe to specific KOL alerts.

CREATE TABLE IF NOT EXISTS group_kol_subscriptions (
    id SERIAL PRIMARY KEY,
    
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    kol_id INTEGER NOT NULL REFERENCES kols(id) ON DELETE CASCADE,
    
    -- Subscription settings
    is_enabled BOOLEAN DEFAULT true,
    notify_on_call BOOLEAN DEFAULT true,          -- Notify when KOL calls a token
    notify_on_buy BOOLEAN DEFAULT false,          -- Notify when KOL buys
    notify_on_sell BOOLEAN DEFAULT false,         -- Notify when KOL sells
    
    -- Who subscribed
    subscribed_by INTEGER REFERENCES users(id),
    subscribed_at TIMESTAMP DEFAULT NOW(),
    
    -- Unique: one subscription per group per KOL
    UNIQUE(group_id, kol_id)
);

CREATE INDEX IF NOT EXISTS idx_group_kol_subs_group ON group_kol_subscriptions(group_id);
CREATE INDEX IF NOT EXISTS idx_group_kol_subs_kol ON group_kol_subscriptions(kol_id);


-- ═══════════════════════════════════════════════════════════════════════════════
-- TOKEN CALLS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Records when KOLs call/promote tokens.
-- This is the core data for KOL performance tracking.

CREATE TABLE IF NOT EXISTS token_calls (
    id SERIAL PRIMARY KEY,
    
    -- Who called
    kol_id INTEGER NOT NULL REFERENCES kols(id) ON DELETE CASCADE,
    
    -- What they called
    chain VARCHAR(20) NOT NULL,
    token_address VARCHAR(64) NOT NULL,
    token_name VARCHAR(255),
    token_symbol VARCHAR(50),
    
    -- Where they called it
    source VARCHAR(50) NOT NULL,                  -- twitter, telegram, on_chain
    source_url TEXT,                              -- Link to the call
    source_message_id VARCHAR(255),               -- Tweet ID or message ID
    
    -- Price at time of call
    call_price DECIMAL(30,18),                    -- Price when called
    call_market_cap DECIMAL(20,2),                -- MC when called
    call_liquidity DECIMAL(20,2),                 -- Liquidity when called
    
    -- Performance tracking (updated periodically)
    ath_price DECIMAL(30,18),                     -- All-time high after call
    ath_multiplier DECIMAL(10,2),                 -- ATH / call price
    ath_timestamp TIMESTAMP,
    
    current_price DECIMAL(30,18),                 -- Current price
    current_multiplier DECIMAL(10,2),             -- Current / call price
    
    -- Outcome
    status VARCHAR(50) DEFAULT 'active',          -- active, hit_target, rugged, dead
    peak_return DECIMAL(10,2),                    -- Best return achieved
    
    -- Detection method
    detected_by VARCHAR(50) DEFAULT 'manual',     -- manual, x_monitor, wallet_monitor
    detected_at TIMESTAMP DEFAULT NOW(),
    
    -- Timestamps
    called_at TIMESTAMP NOT NULL,                 -- When the call was made
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for token call lookups
CREATE INDEX IF NOT EXISTS idx_token_calls_kol ON token_calls(kol_id);
CREATE INDEX IF NOT EXISTS idx_token_calls_token ON token_calls(chain, token_address);
CREATE INDEX IF NOT EXISTS idx_token_calls_called_at ON token_calls(called_at DESC);
CREATE INDEX IF NOT EXISTS idx_token_calls_status ON token_calls(status);


-- ═══════════════════════════════════════════════════════════════════════════════
-- NOTIFICATIONS LOG TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks all notifications sent to groups/users.
-- Useful for analytics and preventing duplicate notifications.

CREATE TABLE IF NOT EXISTS notifications_log (
    id SERIAL PRIMARY KEY,
    
    -- Recipient
    recipient_type VARCHAR(20) NOT NULL,          -- user, group
    recipient_id BIGINT NOT NULL,                 -- telegram_id of user or group
    
    -- Notification type
    notification_type VARCHAR(50) NOT NULL,       -- kol_call, trending, smart_money, etc.
    
    -- Content reference
    reference_type VARCHAR(50),                   -- token_call, scan, etc.
    reference_id INTEGER,                         -- ID in reference table
    
    -- Token info (for deduplication)
    chain VARCHAR(20),
    token_address VARCHAR(64),
    
    -- Message tracking
    telegram_message_id INTEGER,                  -- Telegram message ID
    message_text TEXT,                            -- Stored for reference
    
    -- Status
    status VARCHAR(20) DEFAULT 'sent',            -- pending, sent, failed, clicked
    error_message TEXT,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    clicked_at TIMESTAMP
);

-- Indexes for notification lookups
CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications_log(recipient_type, recipient_id);
CREATE INDEX IF NOT EXISTS idx_notifications_type ON notifications_log(notification_type);
CREATE INDEX IF NOT EXISTS idx_notifications_token ON notifications_log(chain, token_address);
CREATE INDEX IF NOT EXISTS idx_notifications_created ON notifications_log(created_at DESC);

-- Composite index for deduplication checks
CREATE INDEX IF NOT EXISTS idx_notifications_dedup 
ON notifications_log(recipient_type, recipient_id, notification_type, chain, token_address);


-- ═══════════════════════════════════════════════════════════════════════════════
-- SMART MONEY WALLETS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Known profitable/smart money wallets to track.
-- Separate from KOLs - these are wallets, not influencers.

CREATE TABLE IF NOT EXISTS smart_money_wallets (
    id SERIAL PRIMARY KEY,
    
    -- Identity
    address VARCHAR(64) UNIQUE NOT NULL,
    chain VARCHAR(20) NOT NULL DEFAULT 'solana',
    label VARCHAR(255),                           -- Optional label
    
    -- Metrics
    win_rate DECIMAL(5,2) DEFAULT 0,              -- Win rate percentage
    avg_roi DECIMAL(10,2) DEFAULT 0,              -- Average ROI
    total_trades INTEGER DEFAULT 0,
    profitable_trades INTEGER DEFAULT 0,
    
    -- Trust level
    tier VARCHAR(50) DEFAULT 'tracked',           -- whale, alpha, degen, tracked
    source VARCHAR(50) DEFAULT 'manual',          -- manual, imported, detected
    
    -- Status
    is_active BOOLEAN DEFAULT true,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_trade_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_smart_wallets_address ON smart_money_wallets(address);
CREATE INDEX IF NOT EXISTS idx_smart_wallets_chain ON smart_money_wallets(chain);
CREATE INDEX IF NOT EXISTS idx_smart_wallets_tier ON smart_money_wallets(tier);


-- ═══════════════════════════════════════════════════════════════════════════════
-- TRENDING TOKENS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks tokens that are trending based on scan velocity.

CREATE TABLE IF NOT EXISTS trending_tokens (
    id SERIAL PRIMARY KEY,
    
    -- Token info
    chain VARCHAR(20) NOT NULL,
    token_address VARCHAR(64) NOT NULL,
    token_name VARCHAR(255),
    token_symbol VARCHAR(50),
    
    -- Trending metrics
    scans_1h INTEGER DEFAULT 0,                   -- Scans in last hour
    scans_24h INTEGER DEFAULT 0,                  -- Scans in last 24 hours
    unique_users_1h INTEGER DEFAULT 0,            -- Unique users scanning
    unique_groups_1h INTEGER DEFAULT 0,           -- Unique groups scanning
    
    -- Velocity (change rate)
    velocity_score DECIMAL(10,2) DEFAULT 0,       -- Trending velocity
    trend_direction VARCHAR(20) DEFAULT 'stable', -- rising, stable, falling
    
    -- Position
    rank INTEGER,                                 -- Current trending rank
    peak_rank INTEGER,                            -- Best rank achieved
    
    -- Timestamps
    first_trending_at TIMESTAMP,                  -- When it started trending
    last_scan_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT NOW(),
    
    -- Unique constraint
    UNIQUE(chain, token_address)
);

CREATE INDEX IF NOT EXISTS idx_trending_chain ON trending_tokens(chain);
CREATE INDEX IF NOT EXISTS idx_trending_rank ON trending_tokens(rank);
CREATE INDEX IF NOT EXISTS idx_trending_velocity ON trending_tokens(velocity_score DESC);


-- ═══════════════════════════════════════════════════════════════════════════════
-- VIEWS FOR COMMON QUERIES
-- ═══════════════════════════════════════════════════════════════════════════════

-- View: Active groups with settings
CREATE OR REPLACE VIEW v_groups_with_settings AS
SELECT 
    g.*,
    gs.auto_scan_enabled,
    gs.trending_enabled,
    gs.kol_calls_enabled,
    gs.smart_money_enabled,
    gs.max_scans_per_hour,
    gs.cooldown_seconds
FROM groups g
LEFT JOIN group_settings gs ON g.id = gs.group_id
WHERE g.is_active = true;

-- View: KOL performance summary
CREATE OR REPLACE VIEW v_kol_performance AS
SELECT 
    k.*,
    COUNT(tc.id) as total_calls_count,
    AVG(tc.peak_return) as avg_return,
    COUNT(CASE WHEN tc.peak_return >= 100 THEN 1 END) as calls_2x_plus,
    COUNT(CASE WHEN tc.status = 'rugged' THEN 1 END) as rugged_calls
FROM kols k
LEFT JOIN token_calls tc ON k.id = tc.kol_id
GROUP BY k.id;

-- View: Recent token calls with KOL info
CREATE OR REPLACE VIEW v_recent_calls AS
SELECT 
    tc.*,
    k.name as kol_name,
    k.x_handle as kol_x_handle,
    k.tier as kol_tier,
    k.win_rate as kol_win_rate
FROM token_calls tc
JOIN kols k ON tc.kol_id = k.id
ORDER BY tc.called_at DESC;
