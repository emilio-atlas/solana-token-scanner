# Groups & KOL Tracking Architecture

## Overview

This document describes the infrastructure for:
1. **Group Management** - Per-group settings and admin permissions
2. **KOL Tracking** - Influencer monitoring and call recording
3. **Notifications** - Configurable alerts for groups
4. **Smart Money** - Wallet tracking system

---

## Database Schema

### Core Tables

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              GROUPS SYSTEM                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────┐     ┌───────────────┐     ┌──────────────────┐               │
│  │  groups  │────▶│ group_admins  │     │  group_settings  │               │
│  └──────────┘     └───────────────┘     └──────────────────┘               │
│       │                                          │                          │
│       │           ┌─────────────────────────────┘                          │
│       │           ▼                                                         │
│       └────▶ ┌────────────────────────┐                                    │
│              │ group_kol_subscriptions │                                    │
│              └────────────────────────┘                                    │
│                           │                                                 │
└───────────────────────────┼─────────────────────────────────────────────────┘
                            │
┌───────────────────────────┼─────────────────────────────────────────────────┐
│                           ▼         KOL SYSTEM                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────┐     ┌───────────────┐     ┌────────────────────┐             │
│  │   kols   │────▶│  token_calls  │────▶│  notifications_log │             │
│  └──────────┘     └───────────────┘     └────────────────────┘             │
│                                                                             │
│  ┌────────────────────┐     ┌──────────────────┐                           │
│  │ smart_money_wallets│     │  trending_tokens │                           │
│  └────────────────────┘     └──────────────────┘                           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Table Definitions

### `groups`
Telegram groups/channels where the bot is active.

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL | Primary key |
| `telegram_id` | BIGINT | Telegram chat ID (unique) |
| `title` | VARCHAR(255) | Group title |
| `username` | VARCHAR(255) | @username if public |
| `group_type` | VARCHAR(50) | group, supergroup, channel |
| `is_active` | BOOLEAN | Bot is active |
| `is_premium` | BOOLEAN | Premium features enabled |
| `member_count` | INTEGER | Member count |
| `total_scans` | INTEGER | Total scans in group |

### `group_admins`
Admin permissions for group configuration.

| Column | Type | Description |
|--------|------|-------------|
| `group_id` | INTEGER | FK to groups |
| `user_id` | INTEGER | FK to users |
| `role` | VARCHAR(50) | owner, admin, moderator |
| `can_edit_settings` | BOOLEAN | Can edit group settings |
| `can_manage_notifications` | BOOLEAN | Can manage notifications |
| `can_manage_kols` | BOOLEAN | Can manage KOL subscriptions |

### `group_settings`
Per-group configurable settings.

| Setting | Type | Description |
|---------|------|-------------|
| **Scan Settings** | | |
| `auto_scan_enabled` | BOOLEAN | Auto-scan pasted addresses |
| `min_score_to_show` | INTEGER | Hide tokens below this score |
| `compact_mode` | BOOLEAN | Use compact message format |
| **Notifications** | | |
| `trending_enabled` | BOOLEAN | Send trending alerts |
| `kol_calls_enabled` | BOOLEAN | Alert on KOL calls |
| `smart_money_enabled` | BOOLEAN | Alert on smart money |
| `new_tokens_enabled` | BOOLEAN | Alert on new tokens |
| **Rate Limits** | | |
| `max_scans_per_hour` | INTEGER | Scan rate limit |
| `cooldown_seconds` | INTEGER | Cooldown between scans |

### `kols`
Key Opinion Leaders (influencers).

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL | Primary key |
| `name` | VARCHAR(255) | Display name |
| `x_handle` | VARCHAR(255) | Twitter/X handle |
| `telegram_handle` | VARCHAR(255) | Telegram handle |
| `wallets` | TEXT (JSON) | Known wallet addresses |
| `primary_wallet` | VARCHAR(64) | Main wallet |
| `followers_count` | INTEGER | X followers |
| `total_calls` | INTEGER | Total token calls |
| `successful_calls` | INTEGER | Calls that hit 2x+ |
| `win_rate` | DECIMAL | Win rate % |
| `tier` | VARCHAR(50) | whale, alpha, degen, unverified |

### `token_calls`
Records of KOL token promotions.

| Column | Type | Description |
|--------|------|-------------|
| `kol_id` | INTEGER | FK to kols |
| `chain` | VARCHAR(20) | Blockchain |
| `token_address` | VARCHAR(64) | Token address |
| `source` | VARCHAR(50) | twitter, telegram, on_chain |
| `source_url` | TEXT | Link to the call |
| `call_price` | DECIMAL | Price when called |
| `call_market_cap` | DECIMAL | MC when called |
| `ath_price` | DECIMAL | ATH after call |
| `ath_multiplier` | DECIMAL | ATH / call price |
| `peak_return` | DECIMAL | Best return % |
| `status` | VARCHAR(50) | active, hit_target, rugged, dead |
| `called_at` | TIMESTAMP | When call was made |

---

## Services

### GroupService

```python
from app.services.group import GroupService

# Initialize
group_service = GroupService(db_pool)

# Get or create group
group = await group_service.get_or_create(
    telegram_id=-1001234567890,
    title="My Trading Group",
    group_type="supergroup"
)

# Check if user is admin
is_admin = await group_service.is_admin(group.id, user_id)

# Get/update settings
settings = await group_service.get_settings(group.id)
await group_service.update_settings(
    group.id,
    updated_by=user_id,
    trending_enabled=True,
    kol_calls_enabled=True
)

# Subscribe to KOL
await group_service.subscribe_to_kol(
    group_id=group.id,
    kol_id=kol.id,
    subscribed_by=user_id
)
```

### KolService

```python
from app.services.kol import KolService

# Initialize
kol_service = KolService(db_pool)

# Create KOL
kol = await kol_service.create_kol(
    name="Crypto Guru",
    x_handle="cryptoguru",
    primary_wallet="ABC123...",
    tier=KolTier.ALPHA
)

# Record a call
call = await kol_service.record_call(
    kol_id=kol.id,
    chain="solana",
    token_address="TokenMint...",
    source=CallSource.TWITTER,
    called_at=datetime.utcnow(),
    call_price=Decimal("0.00001"),
    call_market_cap=Decimal("50000")
)

# Update call performance
await kol_service.update_call_performance(
    call_id=call.id,
    current_price=Decimal("0.00005"),
    ath_price=Decimal("0.0001"),
    status=CallStatus.HIT_TARGET
)

# Get top KOLs
top_kols = await kol_service.get_top_kols(limit=10)
```

---

## Notification Flow

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         NOTIFICATION FLOW                                 │
└──────────────────────────────────────────────────────────────────────────┘

1. KOL CALL DETECTED
   ┌─────────────┐     ┌──────────────┐     ┌─────────────────────────┐
   │ X Monitor   │────▶│ Record Call  │────▶│ Find Subscribed Groups  │
   │ or Wallet   │     │ in DB        │     │                         │
   └─────────────┘     └──────────────┘     └─────────────────────────┘
                                                        │
                                                        ▼
                               ┌─────────────────────────────────────────┐
                               │ For each group:                         │
                               │   1. Check group settings               │
                               │   2. Check if already notified          │
                               │   3. Check rate limits                  │
                               │   4. Send notification                  │
                               │   5. Log notification                   │
                               └─────────────────────────────────────────┘

2. TRENDING TOKEN DETECTED
   ┌─────────────┐     ┌──────────────┐     ┌─────────────────────────┐
   │ Scan        │────▶│ Update       │────▶│ Check velocity          │
   │ Activity    │     │ trending_    │     │ threshold               │
   └─────────────┘     │ tokens       │     └─────────────────────────┘
                       └──────────────┘              │
                                                     ▼
                               ┌─────────────────────────────────────────┐
                               │ For each group with trending_enabled:   │
                               │   1. Check min_scans threshold          │
                               │   2. Check allowed_chains               │
                               │   3. Send trending alert                │
                               │   4. Log notification                   │
                               └─────────────────────────────────────────┘
```

---

## Admin Commands (To Be Implemented)

### Group Settings
```
/settings                    - Show current group settings
/settings scan off           - Disable auto-scan
/settings trending on        - Enable trending alerts
/settings kol on             - Enable KOL call alerts
/settings minscore 50        - Hide tokens below score 50
```

### KOL Management
```
/kol add @cryptoguru         - Add KOL to track
/kol remove @cryptoguru      - Remove KOL
/kol list                    - List tracked KOLs
/kol top                     - Show top performers
/kol stats @cryptoguru       - Show KOL statistics
```

### Notifications
```
/alerts                      - Show notification settings
/alerts trending on          - Enable trending
/alerts kol on               - Enable KOL calls
/alerts smart on             - Enable smart money
```

---

## Running the Migration

```sql
-- Run from psql or pgAdmin
\i app/database/migrations/002_groups_kols.sql
```

Or via Python:

```python
import asyncio
from app.database.connection import DatabasePool

async def run_migration():
    pool = DatabasePool()
    await pool.connect()
    
    with open("app/database/migrations/002_groups_kols.sql") as f:
        sql = f.read()
    
    await pool.execute(sql)
    print("Migration complete!")

asyncio.run(run_migration())
```

---

## Future Considerations

### Trading Bot Integration

The scanner and trading bot should be **separate services** that share:
- Database (users, tokens, signals)
- Redis (real-time signals via pub/sub)

```
Scanner Bot                    Trading Bot
───────────                    ───────────
┌─────────────┐               ┌─────────────┐
│ Scans       │               │ Wallet Mgmt │
│ KOL Track   │──── Redis ───▶│ Auto-Buy    │
│ Alerts      │    Signals    │ Sniping     │
│ Risk Score  │               │ Take Profit │
└─────────────┘               └─────────────┘
       │                             │
       └──────── Shared DB ──────────┘
```

The scanner sends signals like:
- `kol_call:{kol_id}:{token}:{confidence}`
- `smart_money_buy:{wallet}:{token}:{amount}`
- `trending_spike:{token}:{velocity}`

Trading bot subscribes and executes based on user settings.

---

## File Structure

```
app/
├── models/
│   ├── group.py           # Group, GroupAdmin, GroupSettings, GroupKolSubscription
│   ├── kol.py             # Kol, TokenCall, SmartMoneyWallet, TrendingToken, NotificationLog
│   └── __init__.py        # Updated exports
├── services/
│   ├── group.py           # GroupService
│   ├── kol.py             # KolService
│   └── __init__.py
└── database/
    └── migrations/
        ├── 001_initial.sql
        └── 002_groups_kols.sql  # This migration
```
