-- Migration 009: Trading functionality
-- Wallet management, trading settings, and transaction tracking

-- =====================
-- USER WALLETS TABLE
-- =====================
-- Stores linked wallets for each user

CREATE TABLE IF NOT EXISTS user_wallets (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Wallet address (encrypted in application layer)
    wallet_address VARCHAR(64) NOT NULL,
    
    -- Chain (solana, ethereum, etc.)
    chain VARCHAR(20) NOT NULL DEFAULT 'solana',
    
    -- Wallet label/name (user-defined)
    label VARCHAR(100),
    
    -- Verification token (for ownership verification)
    verification_token VARCHAR(64),
    verification_status VARCHAR(20) DEFAULT 'pending', -- pending, verified, failed
    
    -- Is this the default wallet for quick buy?
    is_default BOOLEAN DEFAULT false,
    
    -- Is wallet active?
    is_active BOOLEAN DEFAULT true,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    verified_at TIMESTAMP,
    last_used_at TIMESTAMP
);

-- Index for fast user wallet lookup
CREATE INDEX IF NOT EXISTS idx_user_wallets_user_id ON user_wallets(user_id);
CREATE INDEX IF NOT EXISTS idx_user_wallets_address ON user_wallets(wallet_address);
CREATE INDEX IF NOT EXISTS idx_user_wallets_default ON user_wallets(user_id, is_default) WHERE is_default = true;

-- Unique constraint: one wallet address per user
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_wallets_unique ON user_wallets(user_id, wallet_address, chain);


-- =====================
-- TRADING SETTINGS TABLE
-- =====================
-- User preferences for trading

CREATE TABLE IF NOT EXISTS trading_settings (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    
    -- Default buy amount in SOL
    default_buy_amount DECIMAL(10, 4) DEFAULT 0.5,
    
    -- Slippage tolerance percentage
    slippage_tolerance DECIMAL(5, 2) DEFAULT 1.0, -- 1.0 = 1%
    
    -- Default wallet ID for quick buy (references user_wallets)
    default_wallet_id INTEGER REFERENCES user_wallets(id) ON DELETE SET NULL,
    
    -- Enable quick buy in groups?
    quick_buy_enabled_in_groups BOOLEAN DEFAULT true,
    
    -- Auto-confirm trades (skip confirmation prompt)
    auto_confirm_trades BOOLEAN DEFAULT false,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Index for fast lookup
CREATE INDEX IF NOT EXISTS idx_trading_settings_user_id ON trading_settings(user_id);


-- =====================
-- TRADING TRANSACTIONS TABLE
-- =====================
-- Track all buy/sell transactions for PnL calculation

CREATE TABLE IF NOT EXISTS trading_transactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wallet_id INTEGER REFERENCES user_wallets(id) ON DELETE SET NULL,
    
    -- Transaction type
    transaction_type VARCHAR(10) NOT NULL, -- buy, sell
    
    -- Token information
    chain VARCHAR(20) NOT NULL,
    token_address VARCHAR(64) NOT NULL,
    token_symbol VARCHAR(50),
    token_name VARCHAR(255),
    
    -- Trade details
    amount_sol DECIMAL(18, 9) NOT NULL, -- Amount in SOL
    token_amount DECIMAL(36, 18) NOT NULL, -- Amount of tokens received/sold
    price_per_token DECIMAL(36, 18) NOT NULL, -- Price at time of trade
    
    -- Transaction hash
    tx_hash VARCHAR(128) UNIQUE NOT NULL,
    
    -- Slippage used
    slippage_used DECIMAL(5, 2),
    
    -- Status
    status VARCHAR(20) DEFAULT 'pending', -- pending, confirmed, failed
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    confirmed_at TIMESTAMP
);

-- Indexes for fast queries
CREATE INDEX IF NOT EXISTS idx_trading_transactions_user_id ON trading_transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_trading_transactions_token ON trading_transactions(chain, token_address);
CREATE INDEX IF NOT EXISTS idx_trading_transactions_created ON trading_transactions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trading_transactions_tx_hash ON trading_transactions(tx_hash);
CREATE INDEX IF NOT EXISTS idx_trading_transactions_user_token ON trading_transactions(user_id, chain, token_address);


-- =====================
-- TRADING PNL VIEW
-- =====================
-- Materialized view for fast PnL calculations (optional, can be computed on-demand)

-- Note: We'll calculate PnL on-demand for now, but this view can be created later for performance
-- CREATE MATERIALIZED VIEW IF NOT EXISTS user_pnl_summary AS
-- SELECT ...
