# Trading Functionality Implementation

## Overview
This document outlines the implementation of working trading functionality for the KeroSystems Scanner bot.

## What's Been Implemented

### 1. Database Schema (`009_trading.sql`)
- **user_wallets**: Stores linked wallets for users
- **trading_settings**: User preferences (default buy amount, slippage, etc.)
- **trading_transactions**: Tracks all buy/sell transactions for PnL calculation

### 2. Services Created

#### WalletManager (`app/services/wallet_manager.py`)
- Link/unlink wallets
- Verify wallet ownership (placeholder - needs on-chain verification)
- Get user wallets
- Set default wallet

#### TradingSettingsService (`app/services/trading_settings.py`)
- Manage user trading preferences
- Default buy amount
- Slippage tolerance
- Default wallet selection
- Group settings

#### TradingService (`app/services/trading.py`)
- Prepare buy transactions using Jupiter API
- Record transactions
- Calculate PnL (FIFO method)
- Track transaction status

### 3. Bot Integration
- Services initialized in `bot/main.py`
- Services added to `bot_data` for handler access

## What Still Needs to Be Done

### 1. Transaction Signing Flow
**Challenge**: We cannot sign transactions server-side (requires private key).

**Solutions**:
- **Option A**: Web App Integration
  - User clicks "Quick Buy" → Bot prepares transaction → Opens web app
  - Web app handles wallet connection and signing
  - Transaction submitted on-chain
  - Bot tracks confirmation

- **Option B**: Transaction Instructions
  - Bot prepares transaction
  - Provides transaction data to user
  - User signs manually via wallet
  - User submits transaction hash back to bot

- **Option C**: Signing Service (Custodial)
  - User deposits funds to custodial wallet
  - Service signs transactions
  - Requires trust and security measures

**Recommended**: Option A (Web App) for best UX

### 2. Update Trading Handler
- Replace demo message with actual transaction preparation
- Handle wallet verification checks
- Integrate with web app for signing
- Track transaction confirmations

### 3. Wallet Linking UI
- `/linkwallet` command
- Wallet verification flow
- List linked wallets
- Set default wallet

### 4. Trading Settings UI
- Configure default buy amount
- Set slippage tolerance
- Enable/disable quick buy in groups
- Auto-confirm settings

### 5. PnL Command Enhancement
- Show actual PnL from transactions
- Leaderboard (if desired)
- Badges and stats

### 6. Transaction Confirmation Tracking
- Monitor on-chain transactions
- Update transaction status
- Calculate real-time PnL

## Next Steps

1. **Update Trading Handler** (`bot/handlers/trading.py`)
   - Use TradingService to prepare transactions
   - Check wallet verification
   - Provide transaction to web app or user

2. **Create Wallet Linking Handlers**
   - `/linkwallet <address>` command
   - Verification flow
   - Wallet management UI

3. **Create Trading Settings Handlers**
   - Settings menu for trading preferences
   - Update default amounts
   - Configure slippage

4. **Web App Integration** (if using Option A)
   - Transaction signing interface
   - Wallet connection
   - Transaction submission

5. **Transaction Monitoring**
   - Background task to check transaction status
   - Update database when confirmed
   - Notify users of status changes

## Testing Checklist

- [ ] Link wallet
- [ ] Verify wallet ownership
- [ ] Prepare buy transaction
- [ ] Execute transaction (via web app or manual)
- [ ] Track transaction confirmation
- [ ] Calculate PnL
- [ ] Update trading settings
- [ ] Test in groups vs private chats

## Security Considerations

1. **Never store private keys** - Always require user to sign
2. **Verify wallet ownership** - Use on-chain message signing
3. **Rate limiting** - Prevent abuse of trading endpoints
4. **Transaction validation** - Verify transaction details before recording
5. **Error handling** - Handle failed transactions gracefully

## Notes

- Jupiter API is used for Solana swaps
- FIFO method for PnL calculation (first-in-first-out)
- Transactions tracked by tx_hash for deduplication
- Default wallet system for quick buy convenience
