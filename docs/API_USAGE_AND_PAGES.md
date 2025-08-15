# API Usage & Page Data Flow

How Birdeye (and other) API calls are organized so we avoid redundant calls and keep the bot fast.

---

## 1. Where Data Comes From

### Initial scan (one full run)

All core data is fetched **once** during `ScanService.scan()`. Result is cached in memory (callbacks `_scan_cache`) so **tab clicks do not re-scan**.

| Data | API / source | When |
|------|--------------|------|
| **Market** | **Solana:** `get_token_meme_detail` (1× `GET /defi/v3/token/meme/detail/single`) when meme token; else `get_token_overview_and_market`. EVM: overview + market | Solana tries meme detail first; then security, social in parallel |
| **Security** | `get_token_security` | Same batch |
| **Social** | `get_token_social` | Same batch |
| **Holders** | `get_token_holders` + `get_token_lp_addresses` | After overview (needs supply) |
| **Holder SOL** | `get_wallet_sol_balance` (or Helius) | Only for first **20** holders |
| **Creation** | **Solana meme:** from `meme_info` (creation_time, creator, slot); else `get_token_creation` | Once, then passed to first buyers |
| **First buyers** | `get_first_buyers(..., creation=creation)` | Uses creation, no duplicate call |
| **First buyer balances** | `get_wallet_token_balance` | Only for first **10** buyers |
| **Block 0 snipers** | Birdeye first buyers + slot vs creation_slot | Same block or +2 slots only; % = initial supply taken |
| **Dev wallet** | `get_wallet_token_balance_v2` then v1 | 1–2 calls for creator only |
| **Price history** | No API (placeholder) | — |
| **Health** | `get_token_health` | Optional, with timeout |
| **Chart (card)** | `get_ohlcv` or `get_token_txs_recent` + micro chart | During scan / cinematic |

### Tabs (Market, Security, Holders, First 10 Buyers, Socials)

- **Security, Holders, Social, First Buyers:** Use **cached** `ScanResponse` only. **No extra API calls.**
- **Market:** Uses cache for caption; **one** `get_ohlcv` (or txs) when generating the chart image for the Market view. This is the only extra call on tab switch.

### Refresh / Update Chart

- **Refresh:** Full scan again (all API calls).
- **Update Chart:** Fetches chart data only (`get_ohlcv` or `get_token_txs_recent`), no full scan.

---

## 2. Optimizations Applied

| Change | Before | After |
|--------|--------|-------|
| Overview + Market | 2× `GET /defi/token_overview` | Solana: 1× `get_token_meme_detail` (meme) or 1× `get_token_overview_and_market`; EVM: 1× overview+market |
| Creation | Scan + inside `get_first_buyers` | Fetched once, passed into `get_first_buyers` |
| Holder SOL | All holders (e.g. 30) | First 20 only |
| First buyer balance | First 20 buyers | First 10 buyers |
| Dev history | Disabled (was N× overview/market/creation) | Still disabled |

---

## 3. Page ↔ Data Mapping

| Page | Data used | Extra API on open? |
|------|-----------|--------------------|
| **Market** | `overview`, `market`, optional chart | Yes: 1× chart (OHLCV or txs) |
| **Security** | `security`, `holders` (top 10 %), LP | No |
| **Holders** | `holders` (with SOL for first 20) | No |
| **First 10 Buyers** | `first_buyers` (live balance for first 10) | No |
| **Socials** | `social` | No |

---

## 4. Adding New Data Without Redundancy

1. **Needed for main card or scoring?**  
   Fetch it in `ScanService.scan()` in the right batch (parallel where possible).

2. **Only for one tab?**  
   Prefer:
   - Derive from existing scan result, or
   - Fetch once in scan and store on `ScanResponse`, or
   - If truly on-demand, fetch in the callback and cache on the scan result (or a small side-cache) so the same tab doesn’t refetch every time.

3. **Provider methods used in multiple places?**  
   - Pass already-fetched data (e.g. `creation`) instead of refetching.
   - Use a single “combined” method (e.g. `get_token_overview_and_market`) when one endpoint returns multiple models.

---

## 5. Cache Lifecycle (fresh scan vs cache)

- **New scan (`/scan`):** Always a **full rescan** — scan handler does not read from cache.
- **Refresh button:** Invalidates cache, then **full rescan**. Refresh = always fresh data.
- **Initial scan (stored):** After a successful `/scan`, `cache_initial_scan(chain, address, result)` is called so the same token’s result is reused for tabs.
- **Callback flow:** On button press we use `_get_cached_scan(chain, address)`. On miss we run a full scan and then `_cache_scan(...)`.
- **TTL:** 5 minutes (`CACHE_TTL_SECONDS = 300`). After 5 minutes, the next button press on that token triggers a full scan again. **Every new /scan and every Refresh is a proper rescan;** cache is only for tab switches within 5 min.

This keeps Market, Security, Holders, First 10 Buyers, and Socials on a single scan and avoids duplicate Birdeye calls when switching tabs.
