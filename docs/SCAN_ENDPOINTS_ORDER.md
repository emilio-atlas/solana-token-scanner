# Scan: Endpoints Called in Order

This doc describes **which API endpoints** are called, **in what order**, and **for what data** during a token scan.

---

## 1. Fast scan (`scan_fast`) — ~1–2s, first card

Used for the initial “fast first paint” card (MC, 1h, price, bond, risk placeholders).

### Solana (meme token path)

| Order | Provider method | Birdeye endpoint | What you get |
|-------|-----------------|------------------|--------------|
| 1 | `get_token_meme_detail(chain, address)` | **GET** `/defi/v3/token/meme/detail/single` | Overview + market + meme_info (name, symbol, price, MC, liquidity, **creation_time**, **progress_percent**, **creator**, **source**) |
| 2 | `get_token_security(chain, address)` | **GET** `/defi/token_security` | Creator address, creator balance/%, top10 holder %, freeze/mint |
| 3 | `get_token_social(chain, address)` | **GET** `/defi/token_overview` | Social links from `extensions` (website, twitter, telegram, discord) |
| 4 | `get_token_market_supplement(chain, address)` | **GET** `/defi/token_overview` | volume_24h, buy_24h, sell_24h, price_change_24h/1h, unique_wallets_24h (meme/detail doesn’t return these) |

Steps 2–4 run **in parallel** after step 1. No cache used for this path.

### Solana (non-meme / fallback) or EVM

| Order | Provider method | Birdeye endpoint | What you get |
|-------|-----------------|------------------|--------------|
| 1 | `get_token_overview_and_market(chain, address)` **or** `get_token_overview` + `get_token_market` | **GET** `/defi/token_overview` (once or twice) | Overview (name, symbol, supply, logo) + market (price, MC, volume, buy/sell, changes) |
| 2 | `get_token_security(chain, address)` | **GET** `/defi/token_security` | Creator, top10 %, etc. |
| 3 | `get_token_social(chain, address)` | **GET** `/defi/token_overview` | Social from extensions |

Steps 1–3 run **in parallel**.

After that, scoring runs (no extra endpoints). **No holders, creation, first buyers, forensics, health, or chart** in fast scan.

---

## 2. Full scan (`scan(quick=False)`) — background after first card

Runs after the fast card is shown. Uses **cache** first; if miss, then rate limit check, then the following.

### Phase A: Core (same as fast, then more)

- **Solana meme path:**  
  1) `get_token_meme_detail` → `/defi/v3/token/meme/detail/single`  
  2) In parallel: `get_token_security` → `/defi/token_security`, `get_token_social` → `/defi/token_overview`, `get_token_market_supplement` → `/defi/token_overview`

- **Non-meme / EVM:**  
  Same as fast: overview+market (and optionally overview again for social), plus `/defi/token_security`, all in parallel.

### Phase B: Holders + LP addresses (parallel)

| Order | Provider method | Birdeye endpoint | What you get |
|-------|-----------------|------------------|--------------|
| 1 | `get_token_holders(chain, address, limit=30, total_supply)` | **GET** `/defi/v3/token/holder` | Top holders (owner, ui_amount, % vs total_supply) |
| 2 | `get_token_lp_addresses(chain, address)` | **GET** `/defi/v2/markets` | LP/pool addresses to exclude from Top10 % |

Then: **enrich holders** with SOL balance (up to 20 holders) via Helius `get_balance` (or Birdeye `get_wallet_sol_balance` → `/v1/wallet/token_balance` if used for SOL).

### Phase C: Extended data (parallel batch)

All of the following start together (or as soon as their inputs are ready):

| What | Provider method | Birdeye / Helius endpoint | What you get |
|------|-----------------|---------------------------|--------------|
| **Forensics** | `forensics.analyze_launch(token_address, …)` | **Helius:** `get_signatures_for_address` (token, 500), `get_transactions_batch`, `get_token_balance`, `get_token_largest_accounts`, `get_signatures_for_address` (per wallet) | Bundles, snipers, dev sold %, fresh wallets |
| **Creation** | `get_token_creation(chain, address)` (if not from meme_info) | **GET** `/defi/token_creation_info` | block_time, creator, slot, tx_hash |
| **First buyers** | `get_first_buyers(chain, address, creation=…)` | **GET** `/defi/txs/token` (paginated, `sort_type=asc`, `tx_type=swap`) | Oldest swaps first; then creation from token_creation or first tx |

`get_first_buyers` internally uses:

- `get_token_creation` (if not provided) → `/defi/token_creation_info`
- `get_token_txs_chronological` (paginated) → **GET** `/defi/txs/token` (asc, swap)

Then (after first buyers list is ready):

- **First buyer statuses:** for each of first 10 buyers: `get_wallet_token_balance` → **GET** `/v1/wallet/token_balance` or **POST** `/wallet/v2/token-balance` (and optionally Helius for SOL).
- **Fresh wallets:** `get_wallets_first_funded(chain, wallets)` → **POST** `/wallet/v2/tx/first-funded` (up to 20 wallets).
- **PnL (per-token):** `get_wallet_pnl_for_token(chain, token_address, wallets)` → **GET** `/trader/v2/pnl/list_wallet` (up to 20 wallets).
- **PnL (wallet-level) + SOL:** `get_wallets_pnl_batch(wallets, duration="30d")` → **GET** `/trader/v2/pnl/list_wallet` (or similar); plus Helius `get_balance` for SOL.

### Phase D: Dev analysis (after creator is known)

- Creator from: `token_security.creator_address` > `meme_info.creator` > `creation.creator_address`.
- If creator exists and security already has dev data: **GET** `/defi/token_security` already gave creator_balance / creator_percentage; then Helius `get_balance(creator)` for SOL.
- If creator exists but no dev in security: `_analyze_dev_wallet` → **POST** `/wallet/v2/token-balance` (or **GET** `/v1/wallet/token_balance`) for dev token balance; then Helius `get_balance(creator)` for SOL.
- `get_dev_history(chain, dev_address, current_token)` is **disabled** (returns `None`); when enabled it would call **GET** `/v1/wallet/token_list` and then creation/overview/market per token.

### Phase E: Price history (ATH)

| Provider method | Birdeye endpoint | What you get |
|-----------------|------------------|--------------|
| `get_ohlcv_range(chain, address, time_from, time_to, timeframe)` | **GET** `/defi/ohlcv` | Candles; max `h` = ATH price |
| Fallback: `get_price_stats(chain, address, timeframes="24h,7d")` | **GET** `/defi/v3/price/stats/single` | high, low, price, price_change_percent |

### Phase F: Optional (time-bounded)

| What | Provider method | Endpoint | What you get |
|------|-----------------|----------|--------------|
| **Health** | `get_token_health(chain, address)` | **GET** `/defi/v3/token/trade-data/single` | last_trade, volume, liquidity, trade_24h → dead/rugged/abandoned |
| **Smart money** | `smart_money.analyze(…)` | (internal: wallet PnL / stats) | Win rate, smart-money flags |

After all of the above: **scoring** (no extra HTTP), then **cache set** and **rate limit set**.

---

## 3. Chart (handler / background)

Not part of `scan_fast` or `scan()`; called separately when building the card image.

- **1m chart (default):** `get_ohlcv(chain, address, timeframe="1m", limit=60)` → **GET** `/defi/ohlcv`.
- **1s chart (ultra-fresh token):** `get_token_txs_recent(chain, address, limit=200)` → **GET** `/defi/txs/token` (paginated, desc); then 1s OHLC built from txs locally (no extra OHLCV endpoint).

---

## 4. Summary table (Birdeye + Helius)

| Endpoint | Used in | Purpose |
|----------|---------|--------|
| **GET** `/defi/v3/token/meme/detail/single` | Fast + Full (Solana meme) | Overview, market, meme_info (age, bond, creator) |
| **GET** `/defi/token_overview` | Fast + Full | Overview/market/supplement/social |
| **GET** `/defi/token_security` | Fast + Full | Creator, top10 %, dev balance/% |
| **GET** `/defi/v3/token/holder` | Full only | Top holders |
| **GET** `/defi/v2/markets` | Full only | LP addresses for Top10 exclusion |
| **GET** `/defi/token_creation_info` | Full only | Creation time, creator (when not meme) |
| **GET** `/defi/txs/token` | Full + chart | First buyers (asc), recent txs (1s chart) |
| **GET** `/defi/ohlcv` | Full (ATH) + chart | OHLCV for ATH and 1m chart |
| **GET** `/defi/v3/price/stats/single` | Full (ATH fallback) | 24h/7d high/low |
| **GET** `/defi/v3/token/trade-data/single` | Full (health) | Trade activity, health |
| **GET** `/v1/wallet/token_balance` | Full | Dev/holder token balance, SOL balance fallback |
| **POST** `/wallet/v2/token-balance` | Full | Dev/first-buyer token balance (preferred) |
| **POST** `/wallet/v2/tx/first-funded` | Full | Fresh wallet detection |
| **GET** `/trader/v2/pnl/list_wallet` | Full | PnL per wallet (and per-token when used) |
| **Helius** `get_signatures_for_address`, `get_transactions_batch`, `get_balance`, `get_token_balance`, `get_token_largest_accounts` | Full (forensics) | Bundles, snipers, dev sold %, fresh wallets |

`get_dev_history` (and thus `/v1/wallet/token_list`) is currently **disabled** and not called.
