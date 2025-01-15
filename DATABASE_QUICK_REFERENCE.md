# Database Tables - Quick Reference

## ✅ ACTIVELY USED (Main Scanner Bot)

| Table | Purpose | Used In |
|-------|---------|---------|
| `users` | Telegram user tracking | `user.py` |
| `heuristics` | Scoring rules/weights | `scoring/` |
| `scan_history` | Scan records | `scan.py` |
| `groups` | Group management | `group.py` |
| `group_settings` | Per-group config | `group.py` |
| `group_admins` | Admin permissions | `group.py` |
| `group_messages` | Message tracking | `group_tracker.py` |
| `kols` | KOL tracking | `kol.py` |
| `token_calls` | KOL token calls | `kol.py` |
| `group_kol_subscriptions` | KOL subscriptions | `group.py` |
| `trending_tokens` | Trending feature | `trending.py` |
| `smart_money_wallets` | Smart money tracking | `smart_money.py` |
| `user_wallets` | Trading wallets | `wallet_manager.py` ⭐ NEW |
| `trading_settings` | Trading prefs | `trading_settings.py` ⭐ NEW |
| `trading_transactions` | Trade history | `trading.py` ⭐ NEW |

## ⚠️ CONDITIONAL USAGE

| Table | Purpose | When Used |
|-------|---------|-----------|
| `pf_*` tables | Pump.fun tracking | Only if PumpfunPipeline running |
| `notifications_log` | Notification tracking | May be used for deduplication |

## ❓ UNKNOWN/LEGACY (Check Usage)

| Table | Status | Action Needed |
|-------|--------|---------------|
| `insider_wallets` | ❓ Not in migrations | Check if referenced |
| `high_convictions` | ❓ Not in migrations | Check if referenced |
| `wallets` | ❓ Not in migrations | May be legacy, check vs `user_wallets` |

## 📊 VIEWS (Computed, Not Tables)

| View | Purpose |
|------|---------|
| `v_groups_with_settings` | Groups + settings join |
| `v_kol_performance` | KOL metrics summary |
| `v_recent_calls` | Recent calls with KOL info |
| `v_group_activity` | Group activity stats |

---

## 🎯 BY FEATURE

**Core Scanning**: `users`, `scan_history`, `heuristics`  
**Groups**: `groups`, `group_settings`, `group_admins`, `group_messages`  
**KOL System**: `kols`, `token_calls`, `group_kol_subscriptions`  
**Trending**: `trending_tokens`  
**Smart Money**: `smart_money_wallets`  
**Trading**: `user_wallets`, `trading_settings`, `trading_transactions` ⭐ NEW  
**Pumpfun**: `pf_*` tables (separate service)

---

## 🧹 CLEANUP CANDIDATES

1. **Check these tables exist and are unused**:
   - `insider_wallets`
   - `high_convictions`  
   - `wallets` (if replaced by `user_wallets`)

2. **Run this SQL to check**:
   ```sql
   SELECT table_name 
   FROM information_schema.tables 
   WHERE table_schema = 'public' 
   ORDER BY table_name;
   ```

3. **Then search codebase**:
   ```bash
   grep -r "FROM insider_wallets" app/
   grep -r "FROM high_convictions" app/
   grep -r "FROM wallets" app/ | grep -v "user_wallets"
   ```
