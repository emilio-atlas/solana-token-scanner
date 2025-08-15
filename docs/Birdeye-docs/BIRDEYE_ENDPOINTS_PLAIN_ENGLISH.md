# Birdeye API Endpoints — Plain English Guide

This document explains **what each Birdeye endpoint does** and **when to use which one**, in plain English. Especially useful when several endpoints look similar (e.g. the multiple PnL endpoints).

**Yes — the Birdeye doc files do contain valid parameters.** Each `.md.txt` file in `Birdeye-docs` includes OpenAPI JSON with `parameters`, `schema`, `enum`, `minimum`/`maximum`, and `default`. This guide pulls that into one place so you can see exactly which endpoints support e.g. **7d** and which do not.

**Headers (all endpoints):** `X-API-KEY` (required). `x-chain` (optional, default usually `solana`) — use the enum values listed per endpoint; not all endpoints support all chains.

---

## Table of contents

1. [Wallet, Net Worth & PnL](#wallet-net-worth--pnl) — PnL (summary, details, per-token, multiple), net worth (current, history, details, multiple), wallet portfolio, tx list, first-funded, top traders, gainers-losers
2. [Price & OHLCV](#price--ohlcv) — price, multi_price, history, historical_price_unix, OHLCV (token, base_quote, pair), price_volume
3. [Stats](#stats-token-overview-market-data-trade-data) — token_overview, market-data, trade-data, meta-data, price-stats, pair overview, exit-liquidity
4. [Security](#security) — token_security
5. [Transactions](#transactions-trades-txs) — txs/token, txs/pair, seek_by_time, v3 token txs, mint-burn, v3 txs, latest-block
6. [Holder](#holder) — v3 token holder, holder distribution, holder batch
7. [Token & market list](#token--market-list) — tokenlist, v3 list, scroll, new_listing, v2 markets
8. [All-time & history](#all-time--history) — all-time trades single/multiple
9. [Creation & trending](#creation--trending) — token_creation_info, token_trending
10. [Balance & transfers](#balance--transfers) — token_balance, balance-change, transfer
11. [Meme](#meme) — meme list, meme detail
12. [Blockchain & utils](#blockchain--utils) — networks, search, credits
13. [Websockets](#websockets-real-time) — price/OHLCV, token stats, txs, wallet txs, large txs, new listing, new pair
14. [Quick reference "I want to…"](#quick-reference-i-want-to)
15. [Valid parameters per endpoint](#valid-parameters-per-endpoint-from-birdeye-docs) — full parameter tables with enums, min/max, defaults

---

## Wallet, Net Worth & PnL

### PnL endpoints — which one to use

| Endpoint | What it does in plain English | When to use it |
|----------|--------------------------------|----------------|
| **GET /wallet/v2/pnl** | **PnL per token for ONE wallet.** You pass one wallet + a list of token addresses (max 50). Response: for each token, how much that wallet bought/sold, cost basis, realized/unrealized PnL, avg buy/sell price, win/loss counts. | **Use when:** You want “how did this wallet perform on these specific tokens?” (e.g. your app tracks one user’s portfolio and you want PnL for each token they hold or traded). **Note:** Marked deprecated in docs; prefer summary or details where possible. |
| **GET /wallet/v2/pnl/summary** | **One number (or a few) for the whole wallet.** One wallet, optional time window (all / 90d / 30d / 7d / 24h). Returns: total invested, total sold, current value, realized PnL, unrealized PnL, total trade count, win/loss count, win rate. No per-token breakdown. | **Use when:** You only need “how is this wallet doing overall?” — e.g. dashboard total, leaderboard row, or “are they up or down in the last 7d?” |
| **GET /wallet/v2/pnl/multiple** | **PnL for MANY wallets on ONE token.** You pass one token address + a list of wallets (max 50). Response: for each wallet, that wallet’s stats on that token (buys, sells, holding, realized/unrealized PnL, avg prices). | **Use when:** “How did different wallets perform on this one token?” — e.g. compare top holders’ PnL on a meme coin, or leaderboard for a single token. |
| **POST /wallet/v2/pnl/details** | **PnL for ONE wallet, broken down per token, with filters.** You pass wallet + optional token list, duration, sort (e.g. by value or last_trade), limit/offset. Returns: list of tokens with full PnL/cashflow/counts per token, plus an overall summary (win rate, etc.). Max 100 tokens per request. | **Use when:** You want “this wallet’s PnL per token” with sorting, pagination, and optional time window — e.g. portfolio PnL table, “best/worst tokens” for that wallet. **Best choice for a detailed per-token PnL view for one wallet.** |

**Summary:**  
- One wallet, one overall number → **pnl/summary**.  
- One wallet, per-token breakdown (with sort/pagination) → **pnl/details** (POST).  
- One wallet, per-token but you specify the token list (legacy style) → **pnl** (GET, deprecated).  
- One token, many wallets → **pnl/multiple**.

---

### Net worth endpoints

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /wallet/v2/current-net-worth** | **Right now:** total portfolio value of one wallet + list of tokens with balance/price/value. Optional filter (e.g. hide dust). | “What is this wallet worth today?” — portfolio value, holdings list. |
| **GET /wallet/v2/net-worth** | **History:** net worth of one wallet over time (chart data). You specify time range, interval (1h or 1d), direction (back/forward from a time). | “How did this wallet’s value change over the last 30 days?” — net worth chart. |
| **GET /wallet/v2/net-worth-details** | **Snapshot on a specific date:** asset breakdown for one wallet at a given time (balance, price, value per token). | “What did this wallet hold on date X?” — historical portfolio composition. |
| **POST /wallet/v2/net-worth-summary/multiple** | **Current net worth for many wallets at once** (max 100). Request body: list of wallet addresses. Returns one total per wallet. | “What are these 50 wallets worth right now?” — batch net worth (e.g. leaderboard, screening). |

---

### Other wallet endpoints

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /v1/wallet/token_list** | **Portfolio (token list)** for one wallet: which tokens they hold, balances, prices, values. | “What tokens does this wallet hold?” — portfolio contents. |
| **GET /v1/wallet/tx_list** | **Transaction history** for one wallet: past trades/transfers with pagination. | “What has this wallet traded?” — activity feed, history. |
| **POST /wallet/v2/tx/first-funded** | **First time the wallet received funds** (or first time it received a specific token). Up to 50 wallets per request. | “When did this wallet get funded?” or “When did they first get this token?” — e.g. “new wallet” detection, age. |
| **GET /defi/v2/tokens/top_traders** | **Top traders for a token** (wallet addresses by volume or activity). | “Who are the biggest traders in this token?” |
| **GET /trader/gainers-losers** | **Gainers and losers:** wallets/traders ranked by PnL (profit/loss). | Leaderboards: “who made the most / lost the most.” |
| **GET /v1/wallet/list_supported_chain** | **List of chains** the wallet APIs support. | Check if Solana (or another chain) is supported. |

---

## Price & OHLCV

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/price** | **Latest price** for one token (e.g. USD). | “What’s the current price of this token?” — ticker, entry price. |
| **GET /defi/multi_price** | **Latest price for many tokens** in one call (max 100). | “Current prices for my list of tokens” — portfolios, comparisons. |
| **GET /defi/history_price** | **Historical price** at a single time (or over a range). | “What was the price at time T?” (single point or series). |
| **GET /defi/historical_price_unix** | **Historical price at multiple unix timestamps** in one request. | “Price at 10 specific timestamps” — backtesting, custom charts (Solana). |
| **GET /defi/ohlcv** | **Candlestick data** (OHLCV) for one token: open, high, low, close, volume. Time range + interval (e.g. 1m, 1h, 1d). Max 1000 candles. | “Candles for charts” — trading view, technical analysis. |
| **GET /defi/ohlcv/base_quote** | **OHLCV for a pair** specified by base + quote token (no pair address needed). | When you want candles for “token A vs token B” without looking up pair address. |
| **GET /defi/ohlcv/pair** | **OHLCV for a specific pair address.** | When you already have the pair/liquidity pool address. |
| **GET /defi/v3/ohlcv/pair** | **V3 OHLCV for a pair** (newer API). | Same idea as ohlcv/pair but v3. |
| **GET /defi/price_volume/single** | **Price and volume** for one token (combined). | “Price and 24h volume” in one call. |
| **GET /defi/price_volume/multi** | **Price and volume for multiple tokens.** | Batch price + volume. |

---

## Stats (token overview, market data, trade data)

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/token_overview** | **Full token stats:** price, market cap, volume, liquidity, metadata (name, symbol, logo), optional multi-timeframe stats. | “Everything about this token in one call” — token page, dashboards. **You already use this in smart-goat for price + metadata.** |
| **GET /defi/v3/token/market-data** | **Market data** for one token (v3). Often volume, liquidity, possibly MC. | When you need v3 market metrics specifically. |
| **GET /defi/v3/token/market-data/multiple** | **Market data for many tokens** in one request. | Batch market data. |
| **GET /defi/v3/token/trade-data/single** | **Trade/volume stats** for one token (e.g. buy/sell volume, tx counts by timeframe). Optional frames (1m, 5m, 1h, etc.). | “How much buying vs selling?” “Volume in last 1h?” — velocity, flow. |
| **GET /defi/v3/token/trade-data/multiple** | **Trade data for multiple tokens.** | Same as above, batch. |
| **GET /defi/v3/token/meta-data/single** | **Metadata only:** name, symbol, logo, decimals, etc. | When you only need identity/metadata, not price. |
| **GET /defi/v3/token/meta-data/multiple** | **Metadata for multiple tokens.** | Batch metadata. |
| **GET /defi/v3/price-stats/single** | **Price statistics** for one token (v3): current price, **high**, low, % change per timeframe (1m … 7d). | **Use for ATH:** request `list_timeframe=24h,7d` and use the **high** from the longest window (7d) as ATH price; compute ATH MC and % down from ATH from that. |
| **POST /defi/v3/price-stats/multiple** | **Price stats for multiple tokens.** | Batch. |
| **GET /defi/v3/pair/overview/single** | **Overview for one trading pair** (e.g. liquidity pool). | “Stats for this pair” — AMM/pair view. |
| **GET /defi/v3/pair/overview/multiple** | **Overview for multiple pairs.** | Batch pair overview. |
| **GET /defi/v3/token/exit-liquidity** | **Exit liquidity** for one token (how much liquidity available to sell). | “Can we exit without moving price?” — rug/safety. |
| **GET /defi/v3/token/exit-liquidity/multiple** | **Exit liquidity for multiple tokens.** | Batch. |

---

## Security

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/token_security** | **Security/rug metrics:** holder count, top 10 holder %, creator balance %, freeze authority, mint authority, etc. | “Is this token safe?” — rug check, dev dump, concentration. **You use this in smart-goat for is_safe_token / check_token_safety.** |

---

## Transactions (trades, txs)

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/txs/token** | **List of trades** for one token. Pagination (offset/limit), filter by tx_type (e.g. swap). | “Recent buys/sells for this token” — activity feed, unique buyers (you use this for count_unique_buyers). |
| **GET /defi/txs/token/seek_by_time** | **Trades for a token** with time-based cursor (seek by timestamp). | Paginate trades by time (e.g. “trades after T”). |
| **GET /defi/txs/pair** | **Trades for a pair** (liquidity pool). | Activity on a specific pair. |
| **GET /defi/txs/pair/seek_by_time** | **Trades for a pair** with time-based pagination. | Same, paginated by time. |
| **GET /defi/v3/token/txs** | **V3 token transactions.** | Newer tx list for a token. |
| **GET /defi/v3/token/txs-by-volume** | **Token txs** ordered/filtered by volume (e.g. large trades). | “Whale trades” for this token. |
| **GET /defi/v3/token/mint-burn-txs** | **Mint and burn** transactions for a token. | Supply changes, dev mints. |
| **GET /defi/v3/txs** | **Generic v3 transactions** (e.g. by signature or criteria). | When you need v3 tx search. |
| **GET /defi/v3/txs/recent** | **Recent transactions** (e.g. global or filtered). | “Latest txs” feed. |
| **GET /trader/txs/seek_by_time** | **Trader/wallet transactions** with time-based pagination. | “This wallet’s txs” with time cursor. |
| **GET /defi/v3/txs/latest-block** | **Latest block** or block-related tx info. | Sync to chain tip, block number. |

---

## Holder

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/v3/token/holder** | **Holder list** for a token (who holds, how much). Pagination. | “Top holders,” “holder count” — distribution. |
| **GET /holder/v1/distribution** | **Holder distribution** (e.g. bins like 0–1%, 1–5%). | “How concentrated are holders?” |
| **POST /token/v1/holder/batch** | **Holder info for multiple tokens** in one request. | Batch “who holds this token.” |

---

## Token & market list

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/tokenlist** | **List of tokens** (e.g. by chain or tag). | “All tokens on Solana” or filtered list. |
| **GET /defi/v3/token/list** | **V3 token list** (paginated). | Token directory, discovery. |
| **GET /defi/v3/token/list/scroll** | **Token list with scroll cursor** (infinite scroll). | Long token lists. |
| **GET /defi/v2/tokens/new_listing** | **Newly listed tokens.** | “Just listed” feed. |
| **GET /defi/v2/markets** | **Markets** (pairs, DEXes). | List of markets/pairs. |

---

## All-time & history

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/v3/all-time/trades/single** | **All-time trade stats** for one token (or one pair). | “Total volume all time,” “total trades” for a token. |
| **POST /defi/v3/all-time/trades/multiple** | **All-time trade stats for multiple tokens/pairs.** | Batch all-time stats. |

---

## Creation & trending

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/token_creation_info** | **Token creation info** (e.g. creation time, creator, initial liquidity). | “When was this token created?” “Who created it?” — age, creator. |
| **GET /defi/token_trending** | **Trending tokens** (Birdeye’s trending list). | “What’s trending right now?” — discovery. |

---

## Balance & transfers

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /v1/wallet/token_balance** | **Balance of one token** for one wallet. | “How much SOL (or this token) does this wallet have?” |
| **POST /wallet/v2/token-balance** | **Token balance** (v2, possibly batch). | Balance check v2. |
| **GET /wallet/v2/balance-change** | **Balance change** (e.g. over a period). | “How much did balance change?” |
| **POST /token/v1/transfer** | **Transfer history** for a token (who sent/received). | “Transfers of this token.” |
| **POST /token/v1/transfer/total** | **Total transfer count** or aggregate. | Count of transfers. |
| **POST /wallet/v2/transfer** | **Wallet transfers** (v2). | “Transfers to/from this wallet.” |
| **POST /wallet/v2/transfer/total** | **Total transfers** for wallet (v2). | Aggregate. |

---

## Meme

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/v3/token/meme/list** | **Meme token list** (Birdeye’s meme tag). | “List of meme coins.” |
| **GET /defi/v3/token/meme/detail/single** | **Meme token detail** (one token). | Meme-specific metadata or stats. |

---

## Blockchain & utils

| Endpoint | What it does | When to use it |
|----------|--------------|----------------|
| **GET /defi/networks** | **Supported networks/chains.** | “Which chains does Birdeye support?” |
| **GET /defi/v3/search** | **Search** (tokens, pairs, etc.) by name or address. | “Search for SOL or a token name.” |
| **GET /utils/v1/credits** | **API credits** (if on a credit-based plan). | Check remaining quota. |

---

## Websockets (real-time)

| Topic | What it does | When to use it |
|-------|--------------|----------------|
| **Price / OHLCV** | Stream **price or candle updates** for a token or pair. | Live price ticker, live charts. |
| **Base-quote OHLCV** | **Candles** for base/quote pair without pair address. | Live pair charts. |
| **Token stats** | **Token stats** (price, volume, etc.) in real time. | Live token dashboard. |
| **Token pair transactions** | **Trades** for a token/pair as they happen. | Live trade feed. |
| **Wallet transactions** | **Trades** for a wallet as they happen. | “Alert when this wallet trades.” |
| **Track large transactions** | **Large trades** above a threshold. | Whale alerts. |
| **New token listing** | **New tokens** when they list. | “New listing” alerts. |
| **New pair** | **New pairs** when they appear. | New market alerts. |

---

## Quick reference: “I want to…”

- **Wallet total PnL (one number)** → `GET /wallet/v2/pnl/summary`
- **Wallet PnL per token (table with sort/pagination)** → `POST /wallet/v2/pnl/details`
- **Many wallets’ PnL on one token** → `GET /wallet/v2/pnl/multiple`
- **Current portfolio value** → `GET /wallet/v2/current-net-worth`
- **Net worth over time (chart)** → `GET /wallet/v2/net-worth`
- **Current price** → `GET /defi/price` or `GET /defi/token_overview`
- **Price + volume + metadata** → `GET /defi/token_overview`
- **Rug / safety check** → `GET /defi/token_security`
- **Recent trades for a token** → `GET /defi/txs/token`
- **Unique buyers (e.g. for safety)** → Use `GET /defi/txs/token` and count unique buyers from trade owner field
- **Candles for charts** → `GET /defi/ohlcv` or base_quote / pair variants
- **New listings** → `GET /defi/v2/tokens/new_listing` or creation_info
- **Trending** → `GET /defi/token_trending`

If you tell me the exact task (e.g. “per-wallet PnL table for one user” or “compare 20 wallets on one token”), I can point to the single best endpoint.

---

## Valid parameters per endpoint (from Birdeye docs)

These values are taken from the OpenAPI definitions in each endpoint's `.md.txt` file. Use them when calling the API; other values may be rejected.

### Duration / time window — which endpoints have 7d?

| Endpoint | Parameter | Valid values | Default | Notes |
|----------|-----------|--------------|---------|--------|
| **GET /wallet/v2/pnl/summary** | `duration` | **all**, **90d**, **30d**, **7d**, **24h** | all | Has 7d |
| **POST /wallet/v2/pnl/details** | `duration` (body) | Example in docs uses **7d**; likely same as summary (all, 90d, 30d, 7d, 24h). | — | Has 7d (from example) |
| **GET /wallet/v2/pnl** | — | No duration parameter. | — | No time window |
| **GET /wallet/v2/pnl/multiple** | — | No duration parameter. | — | No time window |
| **GET /wallet/v2/net-worth** | `type` | **1h**, **1d** | 1d | Interval for chart. No 7d — use `count` + `type` (e.g. count=7, type=1d = 7 days). |
| **GET /wallet/v2/net-worth** | `direction` | **back**, **forward** | back | Whether `count` is backward or forward from `time`. |
| **GET /wallet/v2/net-worth** | `count` | 1–30 | 7 | Number of intervals (e.g. 7 days if type=1d). |
| **GET /wallet/v2/net-worth-details** | `type` | **1h**, **1d** | 1d | 1h only for last 7 days. |
| **GET /defi/v3/all-time/trades/single** | `duration` | **1m**, **5m**, **30m**, **1h**, **2h**, **4h**, **8h**, **24h**, **3d**, **7d**, **14d**, **30d**, **90d**, **180d**, **1y**, **alltime** | 24h | Has 7d |
| **POST /defi/v3/all-time/trades/multiple** | `duration` | Same as above. | 24h | Has 7d |
| **GET /defi/token_trending** | `time` (timeframe) | **1h**, **4h**, **24h** | 24h | No 7d — only 1h, 4h, 24h |
| **GET /defi/v2/tokens/top_traders** | `time` | **30m**, **1h**, **2h**, **4h**, **6h**, **8h**, **12h**, **24h** | 24h | No 7d |
| **GET /trader/gainers-losers** | `time` | **yesterday**, **today**, **1W** | 1W | No 7d — has 1W instead |

### PnL & wallet — full parameter list

| Endpoint | Params | Valid values / range |
|----------|--------|----------------------|
| **GET /wallet/v2/pnl/summary** | `wallet` | Required. Wallet address. |
| | `duration` | all, 90d, 30d, **7d**, 24h (default: all) |
| **POST /wallet/v2/pnl/details** | Body: `wallet` | Required. |
| | `token_addresses` | Optional array of token addresses. |
| | `sort_type` | **asc**, **desc** (default: desc) |
| | `sort_by` | Doc enum: **last_trade**; example also uses **value** — try both. |
| | `limit` | 1–100 (default: 10) |
| | `offset` | 0–10000 (default: 0) |
| | `duration` | Shown in example as 7d; likely same as summary (all, 90d, 30d, 7d, 24h). |
| **GET /wallet/v2/pnl** | `wallet` | Required. |
| | `token_addresses` | Required. Comma-separated, max 50 tokens. |
| **GET /wallet/v2/pnl/multiple** | `token_address` | One token. |
| | `wallets` | Comma-separated, max 50 wallets. |
| **GET /wallet/v2/net-worth** | `wallet` | Required. |
| | `count` | 1–30 (default: 7) |
| | `type` | 1h, 1d (default: 1d) |
| | `direction` | back, forward (default: back) |
| | `time` | Optional. ISO format, e.g. "2025-07-30 02:00:00". |
| **GET /wallet/v2/current-net-worth** | `wallet` | Required. |
| | `filter_value` | Optional. Return only assets with value ≥ this (number, e.g. 12.5). |
| | `sort_by` | **value** (default) |
| | `sort_type` | desc, asc (default: desc) |
| | `limit` | 1–100 (default: 20) |
| | `offset` | 0–10000 (default: 0) |
| **GET /wallet/v2/net-worth-details** | `wallet` | Required. |
| | `time` | Optional. ISO format; default = current time. |
| | `type` | 1h, 1d (default: 1d). 1h only for last 7 days. |
| | `sort_type` | desc, asc (default: desc) |
| | `limit` | 1–100 (default: 20) |
| | `offset` | 0–10000 (default: 0) |

### Transactions (txs)

| Endpoint | Params | Valid values / range |
|----------|--------|----------------------|
| **GET /defi/txs/token** | `address` | Token address. |
| | `tx_type` | **swap**, **add**, **remove**, **all** (default: swap) |
| | `sort_type` | desc, asc (default: desc) |
| | `limit` | 1–50 (default: 50) |
| | `offset` | 0–9999 (offset + limit ≤ 10000) |
| | `ui_amount_mode` | raw, scaled (default: scaled), Solana only |

### Price & OHLCV

| Endpoint | Params | Valid values / range |
|----------|--------|----------------------|
| **GET /defi/ohlcv** | `type` (timeframe) | **1m**, **3m**, **5m**, **15m**, **30m**, **1H**, **2H**, **4H**, **6H**, **8H**, **12H**, **1D**, **3D**, **1W**, **1M** |
| | `currency` | usd, native (default: usd) |
| **GET /defi/token_overview** | `frames` | Comma-separated: **1m**, **5m**, **30m**, **1h**, **2h**, **4h**, **8h**, **24h**. Solana, Base only. |

### All-time trades

| Endpoint | Params | Valid values / range |
|----------|--------|----------------------|
| **GET /defi/v3/all-time/trades/single** | `address` | Token address. |
| | `duration` | 1m, 5m, 30m, 1h, 2h, 4h, 8h, 24h, 3d, **7d**, 14d, 30d, 90d, 180d, 1y, alltime (default: 24h) |
| | `ui_amount_mode` | raw, scaled, both (default: raw) |
| **POST /defi/v3/all-time/trades/multiple** | `list_address` | Comma-separated token addresses, max 20. |
| | `duration` | Same as single. |

### Search (v3)

| Endpoint | Params | Valid values / range |
|----------|--------|----------------------|
| **GET /defi/v3/search** | `keyword` | Search string. |
| | `chain` | all, solana, ethereum, arbitrum, avalanche, bsc, optimism, polygon, base, zksync, monad, sui, aptos, fogo, mantle (default: all) |
| | `search_type` | all, token, market (default: all) |
| | `search_mode` | exact, fuzzy (default: exact) |
| | `sort_by` | fdv, marketcap, liquidity, price, price_change_24h_percent, … |
| | `sort_type` | desc, asc (default: desc) |

### Websockets — token stats

| Topic | Params | Valid values |
|-------|--------|--------------|
| Token stats (intervals) | `intervals` | **30m**, **1h**, **2h**, **4h**, **8h**, **24h** (no 7d) |
| Token/pair txs | `txsType` | **all**, **add_remove_liquidity**, **add_liquidity**, **remove_liquidity**, **swap** |

### Common enums across many endpoints

- **sort_type**: **asc**, **desc**
- **x-chain** (header): solana, ethereum, arbitrum, avalanche, bsc, optimism, polygon, base, zksync, monad, sui, aptos, fogo, mantle (varies by endpoint)
- **ui_amount_mode** (Solana): **raw**, **scaled** (sometimes **both**)

### Summary: 7d support

- **7d is supported** on: `/wallet/v2/pnl/summary` (duration), `/wallet/v2/pnl/details` (duration in body), `/defi/v3/all-time/trades/single` and `.../multiple` (duration).
- **7d is not a valid option** on: `/wallet/v2/net-worth` (use type=1d + count=7), `/defi/token_trending` (only 1h, 4h, 24h), `/defi/v2/tokens/top_traders` (only up to 24h), `/trader/gainers-losers` (yesterday, today, 1W), websocket token stats (30m–24h).
- For any other endpoint, open the corresponding `.md.txt` in `Birdeye-docs` and look at the `parameters` array in the OpenAPI JSON for the exact `schema.enum` and min/max.
