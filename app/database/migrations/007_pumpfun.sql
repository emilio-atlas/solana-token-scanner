-- ═══════════════════════════════════════════════════════════════════════════════
-- MIGRATION 007: Pump.fun Trend Detection Module
-- ═══════════════════════════════════════════════════════════════════════════════
--
-- This migration adds support for:
--   1. Real-time Pump.fun token mint tracking
--   2. Early buyer detection and scout wallet discovery
--   3. Deployer reputation tracking
--   4. Semantic clustering for narrative detection
--   5. Alert logging
--
-- Run this after 006_internal_heat.sql
-- ═══════════════════════════════════════════════════════════════════════════════


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_TOKENS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Core token tracking for all Pump.fun mints detected via WebSocket.

CREATE TABLE IF NOT EXISTS pf_tokens (
    id SERIAL PRIMARY KEY,
    
    -- Token identity
    mint VARCHAR(64) UNIQUE NOT NULL,
    name VARCHAR(255),
    symbol VARCHAR(50),
    uri TEXT,
    
    -- Creator/deployer info
    creator VARCHAR(64) NOT NULL,
    curve_address VARCHAR(64),
    
    -- Shortlist scoring
    shortlist_score INTEGER DEFAULT 0,
    is_shortlisted BOOLEAN DEFAULT FALSE,
    shortlisted_at TIMESTAMP,
    
    -- Enrichment status
    is_enriched BOOLEAN DEFAULT FALSE,
    enriched_at TIMESTAMP,
    
    -- Market data (populated on enrichment)
    price_usd DECIMAL(30,18),
    market_cap DECIMAL(20,2),
    liquidity_usd DECIMAL(20,2),
    volume_24h DECIMAL(20,2),
    holder_count INTEGER,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for pf_tokens
CREATE INDEX IF NOT EXISTS idx_pf_tokens_mint ON pf_tokens(mint);
CREATE INDEX IF NOT EXISTS idx_pf_tokens_creator ON pf_tokens(creator);
CREATE INDEX IF NOT EXISTS idx_pf_tokens_shortlisted ON pf_tokens(is_shortlisted);
CREATE INDEX IF NOT EXISTS idx_pf_tokens_created ON pf_tokens(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_pf_tokens_score ON pf_tokens(shortlist_score DESC);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_EARLY_BUYS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks the first N buyers for each token within the watch window.

CREATE TABLE IF NOT EXISTS pf_early_buys (
    id SERIAL PRIMARY KEY,
    
    -- Token reference
    mint VARCHAR(64) NOT NULL,
    
    -- Buyer info
    buyer VARCHAR(64) NOT NULL,
    sol_in DECIMAL(20,9),
    tokens_received DECIMAL(30,0),
    
    -- Transaction details
    block_slot BIGINT,
    tx_signature VARCHAR(128),
    
    -- Timing
    bought_at TIMESTAMP NOT NULL,
    seconds_after_creation INTEGER,
    
    -- Unique constraint to prevent duplicates
    UNIQUE(mint, buyer, tx_signature)
);

-- Indexes for pf_early_buys
CREATE INDEX IF NOT EXISTS idx_pf_early_buys_mint ON pf_early_buys(mint);
CREATE INDEX IF NOT EXISTS idx_pf_early_buys_buyer ON pf_early_buys(buyer);
CREATE INDEX IF NOT EXISTS idx_pf_early_buys_bought ON pf_early_buys(bought_at DESC);

-- Foreign key (deferred to allow bulk inserts)
-- Note: We don't enforce FK here because tokens might be inserted concurrently


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_WALLET_STATS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Auto-discovered scout wallets based on early buy frequency.

CREATE TABLE IF NOT EXISTS pf_wallet_stats (
    wallet VARCHAR(64) PRIMARY KEY,
    
    -- Early buy counts (time-windowed)
    early_buys_1h INTEGER DEFAULT 0,
    early_buys_24h INTEGER DEFAULT 0,
    early_buys_7d INTEGER DEFAULT 0,
    early_buys_total INTEGER DEFAULT 0,
    
    -- Performance metrics (calculated periodically)
    avg_entry_seconds DECIMAL(10,2),      -- Avg seconds after token creation
    success_rate DECIMAL(5,2),            -- % of early buys that 2x+
    
    -- Scout detection
    is_scout BOOLEAN DEFAULT FALSE,
    scout_tier VARCHAR(20),               -- alpha, degen, whale, etc.
    
    -- Blacklist/whitelist
    is_blacklisted BOOLEAN DEFAULT FALSE,
    blacklist_reason TEXT,
    is_whitelisted BOOLEAN DEFAULT FALSE,
    whitelist_reason TEXT,
    
    -- Tags for categorization
    tags JSONB DEFAULT '[]',
    
    -- Timestamps
    first_seen TIMESTAMP DEFAULT NOW(),
    last_seen TIMESTAMP,
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for pf_wallet_stats
CREATE INDEX IF NOT EXISTS idx_pf_wallet_stats_scout ON pf_wallet_stats(is_scout);
CREATE INDEX IF NOT EXISTS idx_pf_wallet_stats_early_24h ON pf_wallet_stats(early_buys_24h DESC);
CREATE INDEX IF NOT EXISTS idx_pf_wallet_stats_blacklist ON pf_wallet_stats(is_blacklisted);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_DEPLOYER_STATS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Tracks deployer/creator reputation for spam detection.

CREATE TABLE IF NOT EXISTS pf_deployer_stats (
    wallet VARCHAR(64) PRIMARY KEY,
    
    -- Deploy counts (time-windowed)
    deploys_1h INTEGER DEFAULT 0,
    deploys_24h INTEGER DEFAULT 0,
    deploys_7d INTEGER DEFAULT 0,
    deploys_total INTEGER DEFAULT 0,
    
    -- Quality metrics
    avg_buyer_count DECIMAL(10,2),        -- Avg unique buyers per token
    avg_token_lifespan_hours DECIMAL(10,2), -- Avg hours before token dies
    successful_tokens INTEGER DEFAULT 0,   -- Tokens that reached X threshold
    
    -- Blacklist/whitelist
    is_blacklisted BOOLEAN DEFAULT FALSE,
    blacklist_reason TEXT,
    is_whitelisted BOOLEAN DEFAULT FALSE,
    whitelist_reason TEXT,
    
    -- Timestamps
    first_deploy TIMESTAMP DEFAULT NOW(),
    last_deploy TIMESTAMP,
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for pf_deployer_stats
CREATE INDEX IF NOT EXISTS idx_pf_deployer_stats_deploys_24h ON pf_deployer_stats(deploys_24h DESC);
CREATE INDEX IF NOT EXISTS idx_pf_deployer_stats_blacklist ON pf_deployer_stats(is_blacklisted);
CREATE INDEX IF NOT EXISTS idx_pf_deployer_stats_whitelist ON pf_deployer_stats(is_whitelisted);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_CLUSTERS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Semantic clusters for narrative/theme detection.

CREATE TABLE IF NOT EXISTS pf_clusters (
    id SERIAL PRIMARY KEY,
    
    -- Cluster identity
    label VARCHAR(255),                   -- Human-readable label (can be AI-generated)
    keywords TEXT[],                      -- Representative keywords
    
    -- Centroid embedding (serialized numpy array)
    centroid_vector BYTEA,
    embedding_model VARCHAR(100) DEFAULT 'BAAI/bge-small-en-v1.5',
    
    -- Metrics
    token_count INTEGER DEFAULT 0,
    shortlisted_count INTEGER DEFAULT 0,
    scout_overlap_count INTEGER DEFAULT 0,
    
    -- Activity tracking
    last_token_at TIMESTAMP,
    velocity_1h INTEGER DEFAULT 0,        -- Tokens added in last hour
    
    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    is_trending BOOLEAN DEFAULT FALSE,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for pf_clusters
CREATE INDEX IF NOT EXISTS idx_pf_clusters_active ON pf_clusters(is_active);
CREATE INDEX IF NOT EXISTS idx_pf_clusters_trending ON pf_clusters(is_trending);
CREATE INDEX IF NOT EXISTS idx_pf_clusters_velocity ON pf_clusters(velocity_1h DESC);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_TOKEN_CLUSTERS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Maps tokens to their semantic clusters.

CREATE TABLE IF NOT EXISTS pf_token_clusters (
    id SERIAL PRIMARY KEY,
    
    -- Token reference
    mint VARCHAR(64) NOT NULL,
    
    -- Cluster reference
    cluster_id INTEGER REFERENCES pf_clusters(id) ON DELETE SET NULL,
    
    -- Similarity metrics
    similarity_score DECIMAL(5,4),        -- Cosine similarity to centroid
    
    -- Timestamps
    assigned_at TIMESTAMP DEFAULT NOW(),
    
    -- Unique constraint
    UNIQUE(mint)
);

-- Indexes for pf_token_clusters
CREATE INDEX IF NOT EXISTS idx_pf_token_clusters_mint ON pf_token_clusters(mint);
CREATE INDEX IF NOT EXISTS idx_pf_token_clusters_cluster ON pf_token_clusters(cluster_id);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_ALERTS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Logs all alerts sent for deduplication and analytics.

CREATE TABLE IF NOT EXISTS pf_alerts (
    id SERIAL PRIMARY KEY,
    
    -- Alert type
    alert_type VARCHAR(50) NOT NULL,      -- token, cluster, scout, narrative
    
    -- Reference (polymorphic)
    reference_type VARCHAR(50),           -- mint, cluster_id, wallet
    reference_id VARCHAR(64),
    
    -- Alert details
    score INTEGER,
    title VARCHAR(255),
    message TEXT,
    metadata JSONB DEFAULT '{}',
    
    -- Delivery status
    sent_to_channel BOOLEAN DEFAULT FALSE,
    channel_message_id BIGINT,
    sent_to_users JSONB DEFAULT '[]',     -- Array of user IDs notified
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    sent_at TIMESTAMP
);

-- Indexes for pf_alerts
CREATE INDEX IF NOT EXISTS idx_pf_alerts_type ON pf_alerts(alert_type);
CREATE INDEX IF NOT EXISTS idx_pf_alerts_reference ON pf_alerts(reference_type, reference_id);
CREATE INDEX IF NOT EXISTS idx_pf_alerts_created ON pf_alerts(created_at DESC);

-- Composite index for deduplication
CREATE INDEX IF NOT EXISTS idx_pf_alerts_dedup 
ON pf_alerts(alert_type, reference_id, created_at);


-- ═══════════════════════════════════════════════════════════════════════════════
-- PF_HEURISTICS TABLE
-- ═══════════════════════════════════════════════════════════════════════════════
-- Configurable heuristic rules for shortlist scoring.

CREATE TABLE IF NOT EXISTS pf_heuristics (
    id SERIAL PRIMARY KEY,
    
    -- Heuristic identity
    name VARCHAR(100) UNIQUE NOT NULL,
    category VARCHAR(50) NOT NULL,        -- velocity, scout, deployer, sybil, quality
    description TEXT,
    
    -- Scoring
    weight DECIMAL(3,2) DEFAULT 1.0,
    thresholds JSONB NOT NULL,            -- {"tier1": {"value": 15, "points": 2}, ...}
    
    -- Status
    enabled BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Seed default heuristics
INSERT INTO pf_heuristics (name, category, description, weight, thresholds) VALUES
-- Buyer velocity heuristics
('unique_buyers_count', 'velocity', 'Unique buyer count in first 2-3 minutes', 1.0,
 '{"tier1": {"min": 15, "points": 2}, "tier2": {"min": 25, "points": 4}}'),
('buy_velocity', 'velocity', 'Buys per minute rate', 1.0,
 '{"tier1": {"min": 8, "points": 3}, "tier2": {"min": 12, "points": 5}}'),

-- Scout overlap heuristics
('scout_overlap', 'scout', 'Number of known scout wallets that bought early', 1.2,
 '{"tier1": {"min": 2, "points": 4}, "tier2": {"min": 4, "points": 6}}'),

-- Deployer reputation heuristics
('deployer_blacklisted', 'deployer', 'Deployer is on blacklist', 1.0,
 '{"action": "reject"}'),
('deployer_spam', 'deployer', 'Deployer deploys too many tokens per day', 1.0,
 '{"threshold": 10, "points": -5}'),
('deployer_whitelisted', 'deployer', 'Deployer is on whitelist', 1.0,
 '{"points": 3}'),

-- Sybil detection heuristics
('sybil_pattern', 'sybil', 'Detected sybil/wash trading pattern', 1.0,
 '{"points": -3}'),

-- Name quality heuristics
('name_garbage', 'quality', 'Token name is garbage/spam', 0.8,
 '{"points": -2}'),
('name_clean_meme', 'quality', 'Token name is clean meme format', 0.8,
 '{"points": 1}')

ON CONFLICT (name) DO NOTHING;


-- ═══════════════════════════════════════════════════════════════════════════════
-- VIEWS FOR COMMON QUERIES
-- ═══════════════════════════════════════════════════════════════════════════════

-- View: Recent shortlisted tokens with cluster info
CREATE OR REPLACE VIEW v_pf_shortlisted AS
SELECT 
    t.*,
    tc.cluster_id,
    tc.similarity_score,
    c.label as cluster_label,
    c.token_count as cluster_size
FROM pf_tokens t
LEFT JOIN pf_token_clusters tc ON t.mint = tc.mint
LEFT JOIN pf_clusters c ON tc.cluster_id = c.id
WHERE t.is_shortlisted = true
ORDER BY t.shortlisted_at DESC;

-- View: Active scout wallets
CREATE OR REPLACE VIEW v_pf_scouts AS
SELECT 
    wallet,
    early_buys_24h,
    early_buys_7d,
    early_buys_total,
    scout_tier,
    success_rate,
    tags,
    last_seen
FROM pf_wallet_stats
WHERE is_scout = true AND is_blacklisted = false
ORDER BY early_buys_24h DESC;

-- View: Trending clusters (narrative detection)
CREATE OR REPLACE VIEW v_pf_trending_clusters AS
SELECT 
    c.*,
    COUNT(DISTINCT t.mint) FILTER (WHERE t.created_at > NOW() - INTERVAL '1 hour') as tokens_1h,
    COUNT(DISTINCT t.mint) FILTER (WHERE t.is_shortlisted = true AND t.created_at > NOW() - INTERVAL '1 hour') as shortlisted_1h
FROM pf_clusters c
LEFT JOIN pf_token_clusters tc ON c.id = tc.cluster_id
LEFT JOIN pf_tokens t ON tc.mint = t.mint
WHERE c.is_active = true
GROUP BY c.id
HAVING COUNT(DISTINCT t.mint) FILTER (WHERE t.created_at > NOW() - INTERVAL '1 hour') >= 2
ORDER BY tokens_1h DESC;

-- View: Deployer reputation summary
CREATE OR REPLACE VIEW v_pf_deployer_reputation AS
SELECT 
    wallet,
    deploys_24h,
    deploys_7d,
    avg_buyer_count,
    successful_tokens,
    CASE 
        WHEN is_blacklisted THEN 'blacklisted'
        WHEN is_whitelisted THEN 'whitelisted'
        WHEN deploys_24h >= 10 THEN 'spam_risk'
        WHEN avg_buyer_count >= 20 THEN 'quality'
        ELSE 'neutral'
    END as reputation_tier,
    last_deploy
FROM pf_deployer_stats
ORDER BY deploys_24h DESC;
