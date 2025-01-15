# Database Tables Documentation

## Overview
This document explains what each database table does, whether it's actively used, and where it's referenced in the codebase.

---

## ✅ ACTIVELY USED TABLES

### Core Tables

#### `users`
**Purpose**: Tracks Telegram users for analytics and future monetization  
**Used in**: `app/services/user.py`  
**Status**: ✅ **ACTIVELY USED**  
- User registration/lookup
- Scan counting (`scans_today`, `scans_total`)
- Tier management (`tier`)
- Referral tracking (`referred_by`, `referral_count`)

#### `heuristics`
**Purpose**: Scoring rules that can be adjusted without code changes  
**Used in**: `app/scoring/heuristics.py`, `app/scoring/engine.py`  
**Status**: ✅ **ACTIVELY USED**  
- Stores scoring weights and thresholds
- Categories: holder, whale, market, social, security
- Can be updated via admin without code changes

#### `scan_history`
**Purpose**: Records of all token scans for analytics  
**Used in**: `app/services/scan.py`  
**Status**: ✅ **ACTIVELY USED**  
- Tracks who scanned what token
- Stores scores at time of scan
- Used for analytics and trending

---

### Group Management Tables

#### `groups`
**Purpose**: Tracks Telegram groups/channels where bot is added  
**Used in**: `app/services/group.py`, `app/services/group_tracker.py`  
**Status**: ✅ **ACTIVELY USED**  
- Group registration when bot is added
- Tracks group metadata (title, username, type)
- Links to settings and admins

#### `group_settings`
**Purpose**: Per-group configurable settings  
**Used in**: `app/services/group.py`  
**Status**: ✅ **ACTIVELY USED**  
- Auto-scan settings
- Notification preferences (trending, KOL calls, smart money)
- Rate limiting
- Quick scan mode (`quick_scan_enabled`)

#### `group_admins`
**Purpose**: Tracks which users are admins for which groups  
**Used in**: `app/services/group.py`  
**Status**: ✅ **ACTIVELY USED**  
- Permission management
- Role-based access (owner, admin, moderator)
- Controls who can edit settings

#### `group_messages` (from migration 004)
**Purpose**: Tracks messages in groups for analytics  
**Used in**: `app/services/group_tracker.py`  
**Status**: ✅ **ACTIVELY USED**  
- Message tracking for group activity
- Used for analytics and monitoring

---

### KOL & Token Calls Tables

#### `kols`
**Purpose**: Tracks Key Opinion Leaders (influencers/callers)  
**Used in**: `app/services/kol.py`  
**Status**: ✅ **ACTIVELY USED**  
- KOL registration and lookup
- Performance metrics (win rate, avg return)
- Tier management (whale, alpha, degen, unverified)

#### `token_calls`
**Purpose**: Records when KOLs call/promote tokens  
**Used in**: `app/services/kol.py`  
**Status**: ✅ **ACTIVELY USED**  
- Tracks KOL token calls
- Performance tracking (ATH, multipliers)
- Source tracking (Twitter, Telegram, on-chain)

#### `group_kol_subscriptions`
**Purpose**: Which groups are tracking which KOLs  
**Used in**: `app/services/group.py`  
**Status**: ✅ **ACTIVELY USED**  
- Group subscriptions to KOL alerts
- Notification preferences per subscription

---

### Trending & Analytics Tables

#### `trending_tokens`
**Purpose**: Tracks tokens trending based on scan velocity  
**Used in**: `app/services/trending.py`  
**Status**: ✅ **ACTIVELY USED**  
- Scan velocity tracking
- Ranking system
- Used for `/trending` command

#### `smart_money_wallets`
**Purpose**: Known profitable/smart money wallets to track  
**Used in**: `app/services/smart_money.py`, `app/services/kol.py`  
**Status**: ✅ **ACTIVELY USED**  
- Wallet tracking for smart money detection
- Performance metrics
- Used in scan analysis

---

### Trading Tables (NEW - Migration 009)

#### `user_wallets`
**Purpose**: Stores linked wallets for users  
**Used in**: `app/services/wallet_manager.py`  
**Status**: ✅ **ACTIVELY USED** (Just created)  
- Wallet linking for trading
- Verification status
- Default wallet selection

#### `trading_settings`
**Purpose**: User preferences for trading  
**Used in**: `app/services/trading_settings.py`  
**Status**: ✅ **ACTIVELY USED** (Just created)  
- Default buy amount
- Slippage tolerance
- Group settings

#### `trading_transactions`
**Purpose**: Tracks all buy/sell transactions for PnL  
**Used in**: `app/services/trading.py`  
**Status**: ✅ **ACTIVELY USED** (Just created)  
- Transaction history
- PnL calculation
- Trade tracking

---

### Views (Database Views)

#### `v_groups_with_settings`
**Purpose**: View combining groups and settings  
**Status**: ✅ **ACTIVELY USED**  
- Convenience view for common queries

#### `v_kol_performance`
**Purpose**: KOL performance summary view  
**Status**: ✅ **ACTIVELY USED**  
- Aggregated KOL metrics

#### `v_recent_calls`
**Purpose**: Recent token calls with KOL info  
**Status**: ✅ **ACTIVELY USED**  
- Convenience view for recent calls

#### `v_group_activities` (if exists)
**Purpose**: Group activity summary  
**Status**: ⚠️ **CHECK USAGE** - May be used in analytics

---

## ⚠️ UNUSED OR UNCLEAR TABLES

### Potentially Unused

#### `notifications_log` / `notifications_settings`
**Purpose**: Tracks notifications sent to groups/users  
**Status**: ⚠️ **PARTIALLY USED**  
- Table exists in migration 002
- May be used for notification deduplication
- Check `app/services/group.py` for usage

#### `insider_wallets`
**Purpose**: Unknown - not in migrations reviewed  
**Status**: ❓ **NEEDS INVESTIGATION**  
- May be legacy table
- Check if referenced in code

#### `high_convictions`
**Purpose**: Unknown - not in migrations reviewed  
**Status**: ❓ **NEEDS INVESTIGATION**  
- May be legacy table
- Check if referenced in code

#### `wallets` (separate from `user_wallets`)
**Purpose**: Unknown - may be legacy  
**Status**: ❓ **NEEDS INVESTIGATION**  
- Different from `user_wallets` (trading)
- May be old wallet tracking table
- Check if referenced in code
- **NOT FOUND IN MIGRATIONS** - May be manually created or from external source

#### `pf_tokens`, `pf_early_buys`, `pf_scout_wallets`, `pf_deployers`, `pf_alerts` (Migration 007)
**Purpose**: Pump.fun trend detection module  
**Status**: ⚠️ **CONDITIONAL USAGE**  
- Used by PumpfunPipeline (separate repo/service)
- Only used if PumpfunPipeline is running
- Not used by main scanner bot
- Can be ignored if not using PumpfunPipeline

#### `pf_token_metadata` (Migration 008)
**Purpose**: Pump.fun token metadata caching  
**Status**: ⚠️ **CONDITIONAL USAGE**  
- Used by PumpfunPipeline
- Not used by main scanner bot

---

## 📊 TABLE USAGE SUMMARY

### By Category

**Core Functionality** (Always Used):
- `users` ✅
- `heuristics` ✅
- `scan_history` ✅
- `groups` ✅
- `group_settings` ✅
- `group_admins` ✅

**KOL System** (Used if KOL features enabled):
- `kols` ✅
- `token_calls` ✅
- `group_kol_subscriptions` ✅

**Trending** (Used for `/trending` command):
- `trending_tokens` ✅

**Smart Money** (Used in scan analysis):
- `smart_money_wallets` ✅

**Trading** (New - requires `TRADING_ENABLED=true`):
- `user_wallets` ✅
- `trading_settings` ✅
- `trading_transactions` ✅

**Analytics** (May be used):
- `group_messages` ✅
- `notifications_log` ⚠️

**Unknown/Legacy**:
- `insider_wallets` ❓
- `high_convictions` ❓
- `wallets` ❓

---

## 🔍 HOW TO CHECK IF A TABLE IS USED

1. **Search codebase**:
   ```bash
   grep -r "FROM table_name" app/
   grep -r "INTO table_name" app/
   grep -r "UPDATE table_name" app/
   ```

2. **Check migrations**: See which migration created it

3. **Check services**: Look in `app/services/` for references

4. **Check models**: Look in `app/models/` for model definitions

---

## 🧹 CLEANUP RECOMMENDATIONS

### Safe to Remove (if confirmed unused):
- `insider_wallets` (if not referenced)
- `high_convictions` (if not referenced)
- `wallets` (if replaced by `user_wallets`)

### Keep but Document:
- `notifications_log` - May be used for deduplication
- All views - Convenience queries

---

## 📝 NOTES

- **Views** (`v_*`) are database views, not tables - they're computed from base tables
- **Migration order matters** - Tables depend on each other (foreign keys)
- **Some tables** may be used by external services or future features
- **Always backup** before dropping tables

---

## 🔄 MIGRATION HISTORY

1. `001_initial.sql` - Core tables (users, heuristics, scan_history)
2. `002_groups_kols.sql` - Groups, KOLs, token calls, notifications
3. `003_fix_scan_history.sql` - Fixes to scan_history
4. `004_group_messages_tracking.sql` - Group message tracking
5. `005_quick_scan_setting.sql` - Quick scan feature
6. `006_internal_heat.sql` - Internal heat tracking (check usage)
7. `007_pumpfun.sql` - Pumpfun-specific tables (check usage)
8. `008_pumpfun_metadata.sql` - Pumpfun metadata (check usage)
9. `009_trading.sql` - Trading functionality (NEW)

---

## 🎯 QUICK REFERENCE

**Most Important Tables**:
- `users` - User management
- `scan_history` - Scan tracking
- `groups` + `group_settings` - Group management
- `trending_tokens` - Trending feature
- `trading_*` - Trading (if enabled)

**Check These**:
- `insider_wallets` - Unknown usage
- `high_convictions` - Unknown usage
- `wallets` - May be legacy
