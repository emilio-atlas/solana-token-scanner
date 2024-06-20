-- Initial database schema for KeroSystems Scanner
-- Run this migration to set up the database

-- =====================
-- USERS TABLE
-- =====================
-- Tracks Telegram users for analytics and future monetization

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(255),
    
    -- Subscription tier (free, pro, enterprise)
    tier VARCHAR(50) DEFAULT 'free',
    
    -- Usage tracking
    scans_today INTEGER DEFAULT 0,
    scans_total INTEGER DEFAULT 0,
    
    -- Referral system
    referred_by INTEGER REFERENCES users(id),
    referral_count INTEGER DEFAULT 0,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_scan_at TIMESTAMP
);

-- Index for fast user lookup
CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);


-- =====================
-- HEURISTICS TABLE
-- =====================
-- Scoring rules that can be adjusted without code changes

CREATE TABLE IF NOT EXISTS heuristics (
    id SERIAL PRIMARY KEY,
    
    -- Category: holder, whale, market, social, security
    category VARCHAR(50) NOT NULL,
    
    -- Unique identifier within category (e.g., 'top_holder_pct')
    name VARCHAR(100) NOT NULL,
    
    -- Human-readable description
    description TEXT,
    
    -- Weight multiplier for this heuristic (0.0 - 2.0 typical)
    weight DECIMAL(3,2) DEFAULT 1.0,
    
    -- JSON thresholds for scoring
    -- Example: {"green": 10, "yellow": 25, "red": 50}
    thresholds JSONB NOT NULL,
    
    -- Whether this heuristic is active
    enabled BOOLEAN DEFAULT true,
    
    -- Timestamps
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Unique constraint on category + name
CREATE UNIQUE INDEX IF NOT EXISTS idx_heuristics_category_name 
ON heuristics(category, name);


-- =====================
-- SCAN HISTORY TABLE
-- =====================
-- Records of all token scans for analytics

CREATE TABLE IF NOT EXISTS scan_history (
    id SERIAL PRIMARY KEY,
    
    -- User who performed the scan (nullable for anonymous)
    user_id INTEGER REFERENCES users(id),
    
    -- Telegram chat where scan was performed
    chat_id BIGINT,
    
    -- Token information
    chain VARCHAR(20) NOT NULL,
    address VARCHAR(64) NOT NULL,
    token_name VARCHAR(255),
    token_symbol VARCHAR(50),
    
    -- Score at time of scan
    overall_score DECIMAL(5,2),
    
    -- Full score breakdown as JSON
    scores JSONB,
    
    -- Timestamp
    created_at TIMESTAMP DEFAULT NOW()
);

-- Index for user history lookups
CREATE INDEX IF NOT EXISTS idx_scan_history_user ON scan_history(user_id);

-- Index for token lookups
CREATE INDEX IF NOT EXISTS idx_scan_history_token ON scan_history(chain, address);

-- Index for recent scans
CREATE INDEX IF NOT EXISTS idx_scan_history_created ON scan_history(created_at DESC);


-- =====================
-- SEED DEFAULT HEURISTICS
-- =====================

INSERT INTO heuristics (category, name, description, weight, thresholds) VALUES
-- Holder heuristics
('holder', 'top_holder_pct', 'Top 10 holder concentration percentage', 1.0, 
 '{"green": 15, "yellow": 30, "red": 50}'),
('holder', 'holder_count', 'Total number of token holders', 0.8, 
 '{"green": 1000, "yellow": 100, "red": 50}'),

-- Whale heuristics
('whale', 'smart_money_holders', 'Number of known/labeled wallets holding', 1.2, 
 '{"green": 3, "yellow": 1, "red": 0}'),
('whale', 'top_whale_pct', 'Percentage held by largest holder', 1.0, 
 '{"green": 5, "yellow": 15, "red": 25}'),

-- Market heuristics
('market', 'liquidity_usd', 'Total liquidity in USD', 1.0, 
 '{"green": 100000, "yellow": 10000, "red": 1000}'),
('market', 'volume_24h', '24-hour trading volume in USD', 0.8, 
 '{"green": 50000, "yellow": 10000, "red": 1000}'),
('market', 'buy_sell_ratio', 'Ratio of buys to total trades', 0.6, 
 '{"green": 0.55, "yellow": 0.45, "red": 0.35}'),
('market', 'unique_wallets_24h', 'Unique wallets traded in 24h', 0.7, 
 '{"green": 100, "yellow": 30, "red": 10}'),

-- Social heuristics
('social', 'has_website', 'Token has official website', 0.5, 
 '{"has": true}'),
('social', 'has_twitter', 'Token has Twitter/X presence', 0.7, 
 '{"has": true, "followers_green": 10000, "followers_yellow": 1000}'),
('social', 'has_community', 'Token has Telegram/Discord community', 0.5, 
 '{"has_both": true, "has_one": true}'),

-- Security heuristics
('security', 'mint_revoked', 'Mint authority has been revoked', 1.5, 
 '{"revoked": true}'),
('security', 'freeze_revoked', 'Freeze authority has been revoked', 1.0, 
 '{"revoked": true}'),
('security', 'is_mutable', 'Token metadata is mutable', 0.8, 
 '{"mutable": false}')

ON CONFLICT (category, name) DO NOTHING;
