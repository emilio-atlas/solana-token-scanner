# Kero Trading (in-repo)

Trading API + web app for Kero: wallet setup, quick buy from Telegram, SPNL.

## Layout

- **`trading/api/`** — FastAPI app (wallet, trade, user/link, pnl). Serves `trading/web/` at `/`.
- **`trading/core/`** — Backend: config, models, services, providers, security.
- **`trading/web/`** — Frontend: wallet, settings, link to Telegram, SPNL dashboard.

## Run (Phase 1+)

**From repo root:**
```bash
cd C:\Users\emilk\Desktop\KeroSystems-scanner
uvicorn trading.api.main:app --port 8001 --reload
```

**From inside `trading/`** (run.py adds repo root to path):
```bash
cd trading
python run.py
```

Then open `http://localhost:8001` for the web app. The scanner bot uses `TRADING_API_URL` (e.g. `http://127.0.0.1:8001`) to call this API.

## Env (Phase 2 Helius trading)

See root `.env.example`. For trading execution:

- **Helius RPC:** Set either `HELIUS_HTTPS_URL` (full URL, smart-goat style) or `HELIUS_API_KEY` (scanner style). Trading prefers `HELIUS_HTTPS_URL` if set.
- Optional: `TRADING_DATABASE_URL`, `TRADING_ENCRYPTION_KEY` (for wallet storage later).

## Phase 2 API (Helius + Jupiter Lite)

- **POST /api/v1/trade/quote** — Jupiter Lite quote (no execution). Body: `input_mint`, `output_mint`, `amount_lamports`, `slippage_bps` (optional).
- **POST /api/v1/trade/buy** — Execute buy (SOL → token). Body: `token_mint`, `amount_sol`, `slippage_bps` (optional), `private_key_base58` (for testing; production will use wallet_id).
- **POST /api/v1/trade/sell** — Execute sell (token → SOL). Body: `token_mint`, `amount_tokens`, `token_decimals` (default 6), `slippage_bps`, `private_key_base58`.

Flow matches smart-goat: Helius RPC (solana-py AsyncClient), priority fee via `getPriorityFeeEstimate`, Jupiter Lite (quote + swap), solders signing, send + confirm loop.

## Phases

See `docs/PHASE_2_TRADING_BACKEND_PLAN.md` for full plan. Phase 2 RPC + Jupiter + trade execution is implemented; wallet DB, link, PnL follow.
