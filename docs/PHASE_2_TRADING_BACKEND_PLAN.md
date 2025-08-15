# Phase 2: Trading Backend — Plan

Modular design for RPC (Helius), market data / websocket (Birdeye), wallet/trade services, and DB. Keeps trading easy to extend and test.

---

## 1. Architecture overview

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│  TRADING API (FastAPI)                                                            │
│  /api/v1/wallet/*  /api/v1/trade/*  /api/v1/user/* (link, pnl)                   │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐
│  RPC LAYER              │ │  MARKET DATA LAYER      │ │  DEX LAYER              │
│  (Helius)               │ │  (Birdeye REST + WS)    │ │  (Jupiter)              │
│  • Balance, token accts │ │  • Price, OHLCV         │ │  • Quote, swap tx       │
│  • Send/confirm tx      │ │  • Optional: live price │ │  • Trade execution      │
│  • Token metadata (DAS)  │ │    / OHLCV stream       │ │                         │
└─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘
                    │                   │                   │
                    └───────────────────┼───────────────────┘
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  TRADING SERVICES                                                                │
│  WalletService | BalanceService | TradeService | LinkService | PnlService        │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  DB (PostgreSQL)                                                                  │
│  trading.wallets | trading.telegram_links | trading.trades                       │
└─────────────────────────────────────────────────────────────────────────────────┘
```

Each layer is behind an interface so we can swap implementations (e.g. different RPC or data provider) without changing services.

---

## 2. Reference: smart-goat (Python Helius buy/sell)

The **smart-goat** project (`C:\Users\emilk\Desktop\smart-goat`) already implements Helius-based buying and selling. Phase 2 should align with this proven flow.

### RPC (Helius)

- **Client:** `solana.rpc.async_api.AsyncClient(HELIUS_HTTPS_URL, commitment=Confirmed)` from **solana-py**, not raw aiohttp JSON-RPC.
- **Config:** In smart-goat, `HELIUS_HTTPS_URL` in `.env` (full RPC URL with API key, e.g. `https://mainnet.helius-rpc.com/?api-key=...`). Scanner uses `HELIUS_API_KEY` and builds the URL. Phase 2 can accept either: prefer `HELIUS_HTTPS_URL` if set (smart-goat style), else build from `HELIUS_API_KEY` (scanner style).
- **Send:** `client.send_transaction(signed_tx, opts=TxOpts(skip_preflight=True, max_retries=5, preflight_commitment=Confirmed))`.
- **Confirm:** Poll `client.get_signature_statuses([sig], search_transaction_history=True)` every ~0.5s for up to 60s; treat as confirmed when `status.confirmation_status` is `"confirmed"` or `"finalized"`, and fail when `status.err` is set.
- **Balance:** `client.get_balance(Pubkey.from_string(public_key))` (lamports → SOL).
- **Priority fee:** Helius-specific method `getPriorityFeeEstimate` via JSON-RPC:
  - `method: "getPriorityFeeEstimate"`, `params: [{ "accountKeys": [<program_id>], "options": { "includeAllPriorityFeeLevels": true } }]`.
  - Use `result.priorityFeeLevels.high` (or fallback e.g. 100000).

### Jupiter (swap)

- **API:** **Jupiter Lite API** (`lite-api.jup.ag`), not the v6 quote API.
  - **Quote:** GET `https://lite-api.jup.ag/swap/v1/quote?inputMint=...&outputMint=...&amount=<lamports>&slippageBps=...` (e.g. 9900 = 99% for pump.fun; use lower for normal tokens, e.g. 300 = 3%).
  - **Swap:** POST `https://lite-api.jup.ag/swap/v1/swap` with body:
    - `quoteResponse` (from quote), `userPublicKey`, `wrapAndUnwrapSol: true`, `dynamicComputeUnitLimit: true`, `prioritizationFeeLamports`.
  - Response: `swapTransaction` (base64-encoded serialized `VersionedTransaction`).

### Signing (solders)

- Decode: `tx_bytes = base64.b64decode(swap_tx)`, `transaction = VersionedTransaction.from_bytes(tx_bytes)`.
- Sign: `message = transaction.message`, `message_bytes = to_bytes_versioned(message)`, `signature = keypair.sign_message(message_bytes)`, `signed_tx = VersionedTransaction.populate(message, [signature])`.
- Dependencies: `solders` (keypair, VersionedTransaction, Signature), `solana` (AsyncClient, TxOpts, commitment).

### Summary for Phase 2

- Prefer **solana-py `AsyncClient`** for RPC (send, confirm, balance) so behavior matches smart-goat.
- Use **Jupiter Lite API** (quote + swap) unless we explicitly need v6 features; keep slippage configurable (e.g. 300 bps default, 9900 for pump.fun if needed).
- Use **Helius `getPriorityFeeEstimate`** for dynamic priority fee; fallback to a default (e.g. 100000 lamports).
- Use the same **confirmation loop** (poll `get_signature_statuses` with `search_transaction_history=True`).

---

## 3. RPC layer (Helius)

**Role:** All Solana read/write: balance, token accounts, send transaction, confirm, token metadata (DAS). Align with smart-goat: use **solana-py `AsyncClient(HELIUS_HTTPS_URL)`** for send/confirm/balance; optional DAS via Helius for token metadata.

**Options:**

| Option | Description | Recommendation |
|--------|-------------|----------------|
| **A. Reuse scanner `app.providers.helius`** | Trading imports scanner Helius; add missing methods (send_transaction, confirm_transaction, get_token_metadata) there. | Single Helius instance; scanner and trading share it. Adds trading-specific methods to scanner. |
| **B. Trading-owned RPC in `trading/core/providers`** | New `RpcProvider` interface + `HeliusRpcProvider` in trading; same API key as scanner (from env). | Trading stays self-contained; no changes to scanner. Slight duplication of RPC calls. |

**Recommendation:** **B** for modularity. Trading defines `trading/core/providers/rpc.py` (interface) and `trading/core/providers/helius_rpc.py` (implementation). Use same `HELIUS_API_KEY` from env. Scanner keeps its Helius for forensics; trading uses its own client for balance, send, confirm, token metadata.

**Helius RPC (trading) must support:**

- `get_balance(public_key: str) -> float` (SOL)
- `get_token_accounts(public_key: str) -> list[dict]` (mint, balance, decimals)
- `get_token_metadata(mint: str) -> dict | None` (decimals, symbol, name; DAS or RPC)
- `send_transaction(transaction: VersionedTransaction, skip_preflight: bool) -> str` (signature)
- `confirm_transaction(signature: str, timeout: int) -> bool`

**Helius WebSocket (optional for Phase 2):**

- Use for `signatureSubscribe` (confirm our own txs) or `accountSubscribe` (wallet balance updates).
- Plan: optional module `trading/core/providers/helius_ws.py` (or same class with ws_url). Not required for first version of Phase 2; add when we want live balance or faster confirm feedback.

**Config:** `HELIUS_API_KEY` (required for trading). Optional `HELIUS_WS_URL` for WebSocket later.

**References:** `docs/Helius-docs/`, `docs/Helius-docs/sendtransaction.md`, `docs/Helius-docs/websocket/signaturesubscribe.md`.

---

## 3. Market data layer (Birdeye)

**Role:** Price and OHLCV for tokens (SPNL, optional USD values). Not used for swap execution (Jupiter provides quote).

**Options:**

| Option | Description | Recommendation |
|--------|-------------|----------------|
| **A. Reuse scanner `app.providers.birdeye`** | Trading imports scanner Birdeye; use existing token/price/OHLCV endpoints. | One Birdeye client; scanner and trading share it. |
| **B. Trading-owned data in `trading/core/providers`** | New `MarketDataProvider` interface + `BirdeyeMarketData`; same `BIRDEYE_API_KEY`. | Trading decoupled from scanner; can add caching/rate limits specific to trading. |

**Recommendation:** **B** for modularity. Define `trading/core/providers/market_data.py` (interface) and `trading/core/providers/birdeye_data.py` (implementation). Use same `BIRDEYE_API_KEY`. Only use what trading needs: token price, OHLCV for SPNL.

**Birdeye REST (Phase 2) must support:**

- Token price (e.g. `/defi/price` or multi-price) for a given mint (Solana).
- OHLCV for a pair/token (e.g. `/defi/v3/ohlcv` or equivalent) for PnL / cost basis.

**Birdeye WebSocket (optional / later):**

- Use for real-time price or OHLCV streams (live PnL, alerts).
- Plan: optional module `trading/core/providers/birdeye_ws.py` implementing a small interface (e.g. `subscribe_price(mint, callback)`). Not required for Phase 2 MVP; add when we add live SPNL or alerts.

**Config:** `BIRDEYE_API_KEY` (same as scanner).

**References:** `docs/Birdeye-docs/BIRDEYE_ENDPOINTS_PLAIN_ENGLISH.md`, `docs/Birdeye-docs/Price and OHLCV/`, `docs/Birdeye-docs/Websockets/`.

---

## 4. DEX layer (Jupiter) — align with smart-goat

**Role:** Swap quotes and build swap transactions. Use **Jupiter Lite API** as in smart-goat (see §2).

**Endpoints:**

- **Quote:** GET `https://lite-api.jup.ag/swap/v1/quote?inputMint=...&outputMint=...&amount=<lamports>&slippageBps=<bps>`.
- **Swap:** POST `https://lite-api.jup.ag/swap/v1/swap` with body: `quoteResponse`, `userPublicKey`, `wrapAndUnwrapSol: true`, `dynamicComputeUnitLimit: true`, `prioritizationFeeLamports` (from Helius `getPriorityFeeEstimate`).

**Implementation:** `trading/core/providers/jupiter.py` (Lite API: quote + swap; return base64 `swapTransaction`). Sign with solders as in §2. No API key. Slippage configurable (e.g. default 300 bps; optional 9900 for pump.fun).

---

## 5. Database (PostgreSQL)

**Schema:** Use a dedicated schema `trading` (or prefix tables with `trading_`) so scanner and trading can share the same DB without name clashes.

**Tables:**

| Table | Purpose |
|-------|--------|
| `trading.wallets` | id, public_key, encrypted_private_key, name, created_at |
| `trading.telegram_links` | telegram_user_id (bigint), wallet_id (FK), default_sol_amount, default_slippage_bps, linked_at |
| `trading.trades` | id, wallet_id, telegram_user_id (nullable), trade_type (buy/sell), token_mint, amount_in, amount_out, signature, status, created_at |

**Migrations:** Add `trading/core/database/migrations/` (e.g. `001_trading_tables.sql`). Run on app startup or via a small migration runner.

---

## 6. Trading core layout (modular)

```
trading/core/
├── __init__.py
├── config.py                    # Already exists; add HELIUS_API_KEY, BIRDEYE_API_KEY, ENCRYPTION_KEY, etc.
├── exceptions.py                # Trading-specific (WalletNotFound, QuoteError, TradeExecutionError, etc.)
├── database/
│   ├── __init__.py
│   ├── connection.py           # Pool for trading DB (same DATABASE_URL or TRADING_DATABASE_URL)
│   └── migrations/
│       └── 001_trading_tables.sql
├── models/
│   ├── __init__.py
│   ├── token.py                # SOL_MINT, etc.
│   ├── wallet.py               # WalletCreate, WalletResponse, ...
│   ├── trade.py                # TradeRequest, TradeResponse, QuoteResponse, ...
│   └── user.py                 # TelegramLink, PnlSummary, ...
├── providers/
│   ├── __init__.py
│   ├── rpc.py                   # Abstract RpcProvider interface
│   ├── helius_rpc.py           # Helius implementation (balance, send, confirm, token metadata)
│   ├── market_data.py          # Abstract MarketDataProvider interface
│   ├── birdeye_data.py         # Birdeye implementation (price, OHLCV)
│   ├── jupiter.py               # Jupiter Lite: quote + swap (see §2, §4)
│   └── (later) helius_ws.py    # Optional WebSocket (confirm / account subscribe)
│   └── (later) birdeye_ws.py   # Optional WebSocket (price stream)
├── security/
│   ├── __init__.py
│   └── crypto.py               # Encrypt/decrypt wallet keys (from KeroTrading)
└── services/
    ├── __init__.py
    ├── wallet_service.py       # Create, import, list, get_keypair (uses RPC + crypto)
    ├── balance_service.py      # get_balance (uses RPC + market_data for USD)
    ├── trade_service.py       # get_quote, execute_trade (uses RPC + Jupiter + market_data)
    ├── link_service.py        # link_telegram, get_linked_wallet (uses DB)
    └── pnl_service.py         # get_pnl (uses trades + market_data for current price)
```

---

## 7. API routes (Phase 2)

| Method | Route | Description |
|--------|-------|-------------|
| POST | `/api/v1/wallet/create` | Create wallet |
| POST | `/api/v1/wallet/import` | Import wallet |
| GET | `/api/v1/wallet/list` | List wallets |
| GET | `/api/v1/wallet/{id}/balance` | Balance (SOL + tokens, optional USD) |
| POST | `/api/v1/trade/quote` | Quote (no execution) |
| POST | `/api/v1/trade/buy` | Buy (SOL → token) |
| POST | `/api/v1/trade/sell` | Sell (token → SOL) |
| POST | `/api/v1/user/link-telegram` | Link telegram_user_id ↔ wallet_id |
| GET | `/api/v1/user/trades` | List trades (by telegram_id or wallet_id) |
| GET | `/api/v1/user/pnl` | PnL summary (by telegram_id) |

Later (Phase 4): `POST /api/v1/trade/buy-by-telegram` (for bot one-tap buy).

---

## 8. Dependency injection (modular)

- **RPC:** One `RpcProvider` instance (Helius) created from config, injected into WalletService, BalanceService, TradeService.
- **Market data:** One `MarketDataProvider` instance (Birdeye) injected into BalanceService (USD), PnlService (current price).
- **Jupiter:** One Jupiter instance injected into TradeService.
- **DB:** One pool for `trading` schema; WalletService, LinkService, PnlService, TradeService (for persisting trades) use it.

FastAPI `deps.py` can build these once (e.g. in lifespan or with `lru_cache`) and inject into route handlers.

---

## 9. Implementation order

| Step | Task | Outcome |
|------|------|--------|
| 1 | **Config** — Extend `trading/core/config.py` with HELIUS_API_KEY, BIRDEYE_API_KEY, ENCRYPTION_KEY, DATABASE_URL (or reuse from env). | Trading has all required settings. |
| 2 | **DB** — Add `trading/core/database/connection.py` and `migrations/001_trading_tables.sql`; run migration on startup or script. | Tables `wallets`, `telegram_links`, `trades` exist. |
| 3 | **RPC** — Add RPC layer using **solana-py `AsyncClient(HELIUS_HTTPS_URL)`** (see §2): balance, send_transaction, get_signature_statuses (confirm loop), getPriorityFeeEstimate. Optional: token accounts / token metadata via Helius DAS or RPC. | Trading can read/write Solana like smart-goat. |
| 4 | **Market data** — Add `market_data.py` (interface) and `birdeye_data.py` (price, OHLCV for Solana). | Trading can get token price and OHLCV for SPNL. |
| 5 | **Jupiter** — Add `jupiter.py` using **Jupiter Lite API** (see §2, §4): GET quote, POST swap, base64 swapTransaction; use Helius priority fee in swap body. | Trading can quote and build swaps like smart-goat. |
| 6 | **Security** — Add `security/crypto.py` (encrypt/decrypt keys). | Wallet keys stored encrypted. |
| 7 | **Models** — Add `wallet`, `trade`, `token`, `user` Pydantic models. | Request/response shapes defined. |
| 8 | **Services** — Implement WalletService, BalanceService, TradeService; persist trades in DB. | Core business logic. |
| 9 | **Link + PnL** — Implement LinkService, PnlService; add user routes (link-telegram, trades, pnl). | Bot and web app can link and show PnL. |
| 10 | **API** — Wire wallet/trade/user routes into `trading/api/main.py` with deps. | Phase 2 API complete. |
| (Later) | **Helius WS** — Optional: confirm_transaction via signatureSubscribe or accountSubscribe. | Faster confirm feedback. |
| (Later) | **Birdeye WS** — Optional: subscribe to price/OHLCV for live PnL or alerts. | Real-time data. |

---

## 10. Reuse summary

| Component | Scanner | Trading | Notes |
|-----------|---------|---------|--------|
| **Helius** | `app.providers.helius` (forensics, tx history) | `trading/core/providers/helius_rpc` (balance, send, confirm, metadata) | Same API key; separate clients and interfaces for modularity. |
| **Birdeye** | `app.providers.birdeye` (token scan, OHLCV, etc.) | `trading/core/providers/birdeye_data` (price, OHLCV for PnL) | Same API key; trading uses a thin, focused client. |
| **DB** | `app.database` (scanner tables) | `trading.core.database` (trading schema) | Same PostgreSQL; different schema or table prefix. |
| **Config** | `app.config` | `trading.core.config` | Trading reads HELIUS_API_KEY, BIRDEYE_API_KEY, ENCRYPTION_KEY, DATABASE_URL from repo .env. |

---

## 11. WebSocket roadmap (data tracking)

- **Helius WebSocket**  
  - **Use:** Transaction confirmation (`signatureSubscribe`), or wallet balance changes (`accountSubscribe`).  
  - **When:** After Phase 2 MVP; optional module `helius_ws.py` or extend `helius_rpc.py` with ws_url.

- **Birdeye WebSocket**  
  - **Use:** Real-time price or OHLCV for tokens (live SPNL, alerts).  
  - **When:** After Phase 2 MVP; optional module `birdeye_ws.py`; ref. `docs/Birdeye-docs/Websockets/`.

Both are optional and can be added without changing the existing REST-based RPC and market data interfaces.

---

## 13. Doc references

- **Helius:** `docs/Helius-docs/README.md`, `docs/Helius-docs/sendtransaction.md`, `docs/Helius-docs/websocket/`.
- **Birdeye:** `docs/Birdeye-docs/BIRDEYE_ENDPOINTS_PLAIN_ENGLISH.md`, Price and OHLCV, Websockets.
- **Trading setup:** `docs/TRADING_SETUP_PLAN.md`.

Next step: implement Step 1 (config) and Step 2 (DB), then RPC and market data layers.
