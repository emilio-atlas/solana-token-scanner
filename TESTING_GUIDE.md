# Testing Guide: Wallet Linking, Quick Buy, and PnL Tracking

## Prerequisites

1. **Database Migration**: Ensure migration `009_trading.sql` has been run
   ```bash
   python scripts/run_trading_migration.py
   ```

2. **Environment Variables**: Set in `.env`
   ```
   TRADING_ENABLED=true
   DATABASE_URL=postgresql://...
   ```

3. **Bot Running**: Start the bot
   ```bash
   python scripts/run_bot.py
   ```

---

## 🧪 Testing Steps

### Step 1: Link a Wallet

**Important**: Wallet linking only works in **private chats** with the bot for security.

**Flow**:
1. Click "⚡ QUICK BUY" button on any scan card (in group or private chat)
2. If no wallet linked → Bot sends you a **private message** with setup instructions
3. In the private chat, use: `/linkwallet <your_wallet_address>`

**Command**: `/linkwallet <your_wallet_address>`

**Example**:
```
/linkwallet 7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU
```

**Expected Result**:
- ✅ Wallet linked successfully
- Wallet auto-verified (for testing)
- First wallet becomes default automatically
- Shows confirmation message

**Verify**:
```
/wallets
```
Should show your linked wallet with ✅ verified status and ⭐ default badge.

---

### Step 2: Test Quick Buy Button

1. **Scan a token**:
   ```
   /scan <token_address>
   ```
   Or paste a token address in chat.

2. **Click "⚡ QUICK BUY" button** on the scan card

**Expected Result** (if wallet linked):
- Checks if wallet is linked ✅
- Checks if wallet is verified ✅
- Prepares transaction using Jupiter API
- Shows transaction details:
  - Token info
  - Amount (SOL)
  - Estimated output
  - Price impact

**If wallet NOT linked**:
- Bot sends you a **private message** with setup instructions
- Alert in group: "📩 Check your DMs! I've sent you wallet setup instructions."
- Private message includes:
  - Welcome message
  - Instructions to link wallet
  - Example command

**If wallet not verified**:
- Bot sends you a **private message** with verification instructions
- Alert: "📩 Check your DMs for verification instructions."

---

### Step 3: Test PnL Tracking

**Command**: `/pnl`

**Expected Result** (if no trades yet):
```
📊 Your PnL Summary

💰 Total Invested: $0.00
📈 Realized PnL: $0.00 (🟢 +0.00%)

📊 Statistics:
• Total Trades: 0
• Buys: 0 | Sells: 0
• Win Rate: 0.0%
• Active Holdings: 0

💡 No trades yet. Start trading to see your PnL!
```

**After trades** (when implemented):
- Shows actual PnL calculations
- Win rate
- Trade statistics
- Active holdings

---

## 🔍 Debugging

### Check Database

**View linked wallets**:
```sql
SELECT * FROM user_wallets;
```

**View trading settings**:
```sql
SELECT * FROM trading_settings;
```

**View transactions**:
```sql
SELECT * FROM trading_transactions ORDER BY created_at DESC LIMIT 10;
```

### Check Logs

Look for:
- `[WalletManager]` - Wallet linking logs
- `[TradingService]` - Transaction preparation logs
- `[TradingSettings]` - Settings updates

### Common Issues

1. **"Trading services not initialized"**
   - Check `TRADING_ENABLED=true` in `.env`
   - Restart bot

2. **"No default wallet found"**
   - Link a wallet first: `/linkwallet <address>`
   - Check with `/wallets`

3. **"Wallet not verified"**
   - For testing, wallets auto-verify
   - In production, need on-chain verification

4. **Transaction preparation fails**
   - Check Jupiter API is accessible
   - Verify token address is valid
   - Check wallet has sufficient SOL

---

## 📝 Current Limitations

1. **Transaction Signing**: 
   - Transaction is prepared but not signed automatically
   - User needs to sign manually (or via web app)
   - Full integration coming soon

2. **Wallet Verification**:
   - Currently auto-verified for testing
   - Production will require on-chain message signing

3. **PnL Calculation**:
   - Only realized PnL (from completed sells)
   - Unrealized PnL (current holdings) coming soon

4. **Transaction Tracking**:
   - Transactions recorded when user submits tx_hash
   - Automatic on-chain monitoring coming soon

---

## 🚀 Next Steps

1. **Implement transaction signing flow** (web app or manual)
2. **Add on-chain verification** (message signing)
3. **Add transaction monitoring** (track confirmations)
4. **Add unrealized PnL** (current holdings value)
5. **Add trading settings UI** (configure buy amount, slippage)

---

## 📊 Test Checklist

- [ ] Link wallet with `/linkwallet`
- [ ] List wallets with `/wallets`
- [ ] Verify wallet shows as default
- [ ] Click Quick Buy button on scan card
- [ ] See transaction preparation (if wallet linked)
- [ ] See error message (if wallet not linked)
- [ ] Check `/pnl` shows empty stats initially
- [ ] (Future) Execute actual transaction
- [ ] (Future) Verify transaction recorded
- [ ] (Future) Check PnL updates
