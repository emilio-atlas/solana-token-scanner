# Kero Ultimate Trading Bot — Initial Setup Plan

This doc defines how trading (wallet setup, quick buy in group, notifications, SPNL) lives **inside the KeroSystems-scanner repo** so Kero is one unified bot + web app.

---

## 1. Do we need the web app in this repo?

**Yes.** Keeping the web app in this repo gives you:

- **Single repo** — One clone, one place for scanner + trading + web UI.
- **Shared config** — Same `.env`, same deployment story (bot + trading API + static web).
- **Easier linking** — Web app “Link to Telegram” opens your bot; both live in the same codebase.
- **Clear ownership** — Scanner bot, trading API, and trading web app are one product.

The **trading API** (wallet CRUD, trade execution, link Telegram, SPNL) also lives here under `trading/`. So:

- **KeroSystems-scanner repo** = Scanner bot + Trading bot handlers + Trading API + Trading web app.
- **No separate KeroTrading repo needed** for deployment — we copy/adapt KeroTrading code into `trading/` in this repo. (You can keep KeroTrading repo as reference or archive.)

---

## 2. Repo layout (target structure)

```
KeroSystems-scanner/
├── app/                          # Existing — scanner app (config, services, models, etc.)
├── api/                          # Existing — scanner REST API (scan, health)
├── bot/                          # Existing + trading
│   ├── formatters/
│   ├── handlers/
│   │   ├── trading.py            # NEW — link, buy callback, /pnl, notifications
│   │   ├── callbacks.py          # Existing — add routing for trade:* callbacks
│   │   └── ...
│   ├── keyboards/
│   │   └── scan.py               # Existing — ADD Buy 0.1 / Buy 0.5 (trade:buy:...)
│   └── main.py                   # Register trading handlers (when TRADING_ENABLED)
├── docs/
│   ├── TRADING_SETUP_PLAN.md     # This file
│   └── TRADING_SYSTEM_ARCHITECTURE.md  # (in KeroTrading repo — reference)
├── scripts/
├── trading/                      # NEW — KeroTrading as a sub-project
│   ├── README.md                 # How to run trading API + web
│   ├── api/                      # FastAPI app
│   │   ├── __init__.py
│   │   ├── main.py               # Entry: routes + serve static web
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── deps.py
│   │       └── routes/
│   │           ├── __init__.py
│   │           ├── wallet.py
│   │           ├── trade.py
│   │           └── user.py       # link_telegram, pnl (NEW)
│   ├── core/                     # Trading-specific (no name clash with app/)
│   │   ├── __init__.py
│   │   ├── config.py             # Trading settings (DB, Helius, Jupiter, encryption)
│   │   ├── exceptions.py
│   │   ├── database/
│   │   ├── models/
│   │   ├── providers/            # Helius, Jupiter
│   │   ├── security/            # Crypto for wallet keys
│   │   └── services/            # Wallet, trade, balance, link, pnl
│   └── web/                      # Frontend — wallet, settings, link, SPNL
│       ├── index.html
│       ├── css/
│       └── js/
├── .env.example                  # ADD trading-related vars
├── requirements.txt              # Merge trading deps (solders, cryptography, etc.)
└── README.md
```

**Why `trading/core/` instead of `trading/app/`?**  
The repo already has a top-level `app/` for the **scanner**. Using `trading/core/` avoids two different `app` packages and makes it clear: `app` = scanner, `trading/core` = trading backend.

---

## 3. Processes / how things run

| Process | Command | Purpose |
|--------|---------|--------|
| **Bot** | `python -m bot.main` | Telegram bot (scanner + trading handlers). Calls Trading API over HTTP when user taps Buy or links wallet. |
| **Scanner API** (optional) | `uvicorn api.main:app --port 8000` | Existing scan/health API for external sites. |
| **Trading API** | `uvicorn trading.api.main:app --port 8001` | Wallet, trade, user/link, pnl. Serves `trading/web/` at `/` so the “Kero Terminal” web app is the same origin. |

In production you might run bot and trading API on the same host; the bot uses `TRADING_API_URL` (e.g. `http://localhost:8001` or internal URL) to call the trading API.

---

## 4. Config / env (scanner vs trading)

- **Scanner** (`app/config.py`): `TELEGRAM_BOT_TOKEN`, `BIRDEYE_API_KEY`, `DATABASE_URL`, `HELIUS_API_KEY`, `REDIS_URL`, etc.  
- **Trading** (`trading/core/config.py`):  
  - Can use **same** `DATABASE_URL` or a separate `TRADING_DATABASE_URL` (recommended: same DB, different schema or tables like `trading.wallets`, `trading.telegram_links`, `trading.trades`).  
  - `HELIUS_API_KEY`, `ENCRYPTION_KEY` (for wallet keys), Jupiter (if needed), `TRADING_API_PUBLIC_URL` (for “Link to Telegram” and Web App — e.g. `https://trading.yoursite.com`).

Bot-side (existing `app/config.py`):

- `TRADING_ENABLED=true|false` — If false, no Buy buttons, no trading handlers.
- `TRADING_API_URL` — Bot calls this for buy-by-telegram, link, pnl (e.g. `http://127.0.0.1:8001`).
- `TRADING_WEBAPP_URL` — Already exists; can point to Trading API root (e.g. `https://trading.yoursite.com`) so “KERO TERMINAL” opens the web app.

---

## 5. Implementation phases

### Phase 1 — Structure and wiring (this PR)

- [x] Plan doc (this file).
- [ ] Create `trading/` layout: `trading/api/main.py`, `trading/core/config.py`, `trading/core/__init__.py`, `trading/web/` placeholder.
- [ ] Trading API: minimal FastAPI that mounts health + “ready” and serves `trading/web/` at `/`.
- [ ] Bot: `bot/handlers/trading.py` — stubs for link, buy callback, `/pnl` (return “Trading not configured yet” or call API when ready).
- [ ] Bot: Register trading handlers only when `TRADING_ENABLED=true`; add callback pattern `^trade:` before the generic callback handler.
- [ ] Keyboards: In `bot/keyboards/scan.py`, add “Buy 0.1 SOL” / “Buy 0.5 SOL” with `callback_data` like `trade:buy:0.1:{chain}:{address}` (only if `TRADING_ENABLED`).
- [ ] `.env.example`: `TRADING_ENABLED`, `TRADING_API_URL`, `TRADING_WEBAPP_URL`, and trading-specific vars for `trading/core/config.py`.

### Phase 2 — Trading backend (copy/adapt from KeroTrading)

**See [PHASE_2_TRADING_BACKEND_PLAN.md](PHASE_2_TRADING_BACKEND_PLAN.md)** for modular RPC (Helius), market data (Birdeye REST + optional WebSocket), Jupiter, DB, and implementation order.

- [ ] Config, DB schema, migrations.
- [ ] RPC layer: `trading/core/providers/rpc.py` + `helius_rpc.py` (balance, send, confirm, token metadata).
- [ ] Market data: `trading/core/providers/market_data.py` + `birdeye_data.py` (price, OHLCV).
- [ ] Jupiter, security/crypto, models, services (wallet, balance, trade, link, pnl).
- [ ] API routes: wallet, trade, user (link-telegram, trades, pnl).
- [ ] (Later) Helius WS, Birdeye WS for live data.

### Phase 3 — Web app in repo

- [ ] Copy KeroTrading frontend into `trading/web/` (index.html, css, js).
- [ ] Point assets and API base URL to same origin (Trading API) or `TRADING_API_PUBLIC_URL`.
- [ ] Add “Link to Telegram” flow: opens `t.me/YourBot?start=link_<wallet_id_or_token>`.

### Phase 4 — Bot trading logic

- [ ] Link: handle `start link_XXX` in bot, call Trading API `POST /v1/user/link-telegram`.
- [ ] Buy callback: on `trade:buy:0.1:chain:address`, resolve user’s linked wallet, call `POST /v1/trade/buy-by-telegram` (or quote then confirm in Web App).
- [ ] Notifications: after buy (success/fail), send DM or reply in group.
- [ ] `/pnl`: call `GET /v1/user/pnl?telegram_id=...`, format reply.

### Phase 5 — Polish

- [ ] SPNL dashboard in web app (positions, cost basis, PnL).
- [ ] Optional: quick-buy session (password once in Web App, then one-tap in group for 15 min).
- [ ] Docs: README in `trading/`, update root README.

---

## 6. Callback data namespace (no clash with scanner)

Scanner uses short codes in `ACTION_TO_CB` and format `{code}:{chain}:{address}` (e.g. `m:solana:MINT`).

Trading uses a **prefix** so the trading handler catches it first:

- Pattern: `^trade:`  
- Examples: `trade:buy:0.1:solana:MINT`, `trade:buy:0.5:solana:MINT`  
- 64-byte limit: `trade:buy:0.1:solana:` + 44 char mint = 61 chars. OK.

In `bot/handlers/callbacks.py`, the **generic** handler runs last. Register a dedicated `CallbackQueryHandler` with `pattern="^trade:"` and route to `bot/handlers/trading.py` so scanner and trading never handle each other’s callbacks.

---

## 7. Summary

| Question | Answer |
|----------|--------|
| Web app in this repo? | **Yes** — under `trading/web/`, served by Trading API. |
| Trading API in this repo? | **Yes** — under `trading/api` and `trading/core/`. |
| Same DB as scanner? | Optional; can share `DATABASE_URL` and use separate tables/schema for trading. |
| How many processes? | Bot (1) + Trading API (1). Scanner API is optional. |
| Interference with scanner? | **None** — trading uses `trade:` callback prefix and its own handlers; scanner unchanged except keyboard adds Buy buttons when enabled. |

Next step: implement Phase 1 (structure, stubs, env, and handler registration).
