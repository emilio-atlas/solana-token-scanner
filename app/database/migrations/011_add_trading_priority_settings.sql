-- Add priority and advanced trading settings
ALTER TABLE trading_settings 
ADD COLUMN IF NOT EXISTS transaction_priority VARCHAR(20) DEFAULT 'medium',
ADD COLUMN IF NOT EXISTS max_price_impact_percent DECIMAL(5,2) DEFAULT 5.00,
ADD COLUMN IF NOT EXISTS max_slippage_percent DECIMAL(5,2) DEFAULT 5.00;

COMMENT ON COLUMN trading_settings.transaction_priority IS 'Transaction priority: low, medium, high, very_high';
COMMENT ON COLUMN trading_settings.max_price_impact_percent IS 'Maximum acceptable price impact percentage';
COMMENT ON COLUMN trading_settings.max_slippage_percent IS 'Maximum slippage tolerance percentage';
