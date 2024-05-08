# KeroScanner - Professional Solana Token Scanner

A powerful Telegram bot for scanning Solana tokens with advanced analytics, sniper detection, and visual reporting.

## Features

- **Token Scanning**: Comprehensive token analysis via Birdeye API
- **Dynamic Scan Cards**: Visual reports with candlestick charts
- **Forensics**: Bundle and sniper detection via Helius RPC
- **Smart Money Tracking**: PnL analysis for early buyers
- **Heuristics Scoring**: Database-backed, adjustable scoring rules
- **Multi-timeframe Charts**: 1m, 15m, 1h, 1d candlestick charts
- **LP Exclusion**: Accurate holder concentration (excludes bonding curves)

## Architecture

```
KeroSystems-scanner/
├── app/                          # Core Application Logic
│   ├── cache/                    # Redis caching
│   │   └── redis.py
│   ├── config.py                 # Pydantic settings
│   ├── core/                     # Core utilities
│   │   └── exceptions.py
│   ├── database/                 # Database layer
│   │   ├── connection.py
│   │   └── migrations/           # SQL migrations
│   ├── models/                   # Data models (Pydantic)
│   │   ├── token.py              # Token data structures
│   │   ├── user.py               # User model
│   │   ├── group.py              # Group settings
│   │   ├── kol.py                # KOL tracking
│   │   ├── responses.py          # API responses
│   │   └── scores.py             # Score models
│   ├── providers/                # External API providers
│   │   ├── base.py               # Abstract base
│   │   ├── birdeye.py            # Birdeye API (primary)
│   │   ├── helius.py             # Helius RPC (forensics)
│   │   └── rugcheck.py           # RugCheck API
│   ├── public/                   # Static assets
│   │   ├── fonts/                # Custom fonts
│   │   └── *.png                 # Card templates
│   ├── scoring/                  # Heuristics scoring engine
│   │   ├── engine.py             # Score orchestration
│   │   ├── heuristics.py         # DB-backed rules
│   │   └── calculators/          # Modular score calculators
│   │       ├── dev.py            # Developer analysis
│   │       ├── holder.py         # Holder concentration
│   │       ├── market.py         # Market metrics
│   │       ├── sniper.py         # Sniper detection
│   │       ├── social.py         # Social presence
│   │       └── whale.py          # Whale detection
│   └── services/                 # Business logic
│       ├── scan.py               # Main scan orchestration
│       ├── analyzers/            # Analysis modules (split)
│       │   ├── holder.py         # LP exclusion logic
│       │   └── sniper.py         # Insider detection
│       ├── card/                 # Card generation (split)
│       │   └── layout.py         # Coordinates & colors
│       ├── card_generator.py     # Dynamic scan cards
│       ├── chart_generator.py    # Candlestick charts
│       ├── forensics.py          # Helius forensics
│       ├── smart_money.py        # Smart money tracking
│       └── user.py               # User management
│
├── bot/                          # Telegram Bot Layer
│   ├── main.py                   # Bot entry point
│   ├── formatters/               # Message formatting
│   │   └── scan.py               # Scan result formatters
│   ├── handlers/                 # Command handlers
│   │   ├── scan.py               # /scan command
│   │   ├── callbacks.py          # Button callbacks
│   │   ├── start.py              # /start command
│   │   └── admin.py              # Admin commands
│   └── keyboards/                # Inline keyboards
│       └── scan.py               # Scan result keyboards
│
├── scripts/                      # Utility scripts
│   ├── run_bot.py                # Main entry point
│   ├── seed_heuristics.py        # DB seeding
│   └── migrate_bigint.py         # DB migration
│
├── docs/                         # Documentation
│   ├── Birdeye-docs/             # Birdeye API reference
│   └── Helius-docs/              # Helius API reference
│
└── requirements.txt              # Dependencies
```

## Key Design Principles

1. **Separation of Concerns**
   - `providers/` - External API calls only
   - `services/` - Business logic orchestration
   - `models/` - Data structures (no logic)
   - `scoring/` - Modular, pluggable calculators
   - `bot/` - Telegram-specific code only

2. **Modular Scoring**
   - Each scoring aspect (dev, holder, market, etc.) has its own calculator
   - Heuristics are database-backed for easy adjustment
   - `/admin reload` command refreshes rules without restart

3. **Split Large Files**
   - `analyzers/` - Analysis logic extracted from scan.py
   - `card/` - Card layout constants extracted from card_generator.py

## Setup

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your API keys
   ```

3. **Required environment variables**
   ```
   TELEGRAM_BOT_TOKEN=your_bot_token
   BIRDEYE_API_KEY=your_birdeye_key
   HELIUS_API_KEY=your_helius_key (optional, for forensics)
   DATABASE_URL=postgresql://...
   ```

4. **Seed the database**
   ```bash
   python scripts/seed_heuristics.py
   ```

5. **Run the bot**
   ```bash
   python scripts/run_bot.py
   ```

### Local development (separate bot token)

To run the bot locally without conflicting with the deployed instance (Telegram allows only one process per token), use a **test bot** for local runs:

1. Create a test bot with [@BotFather](https://t.me/BotFather) (e.g. "Kero Scanner Test").
2. In `.env`, set `TELEGRAM_BOT_TOKEN` to your **test** bot token when running locally (swap back to the production token before deploying).
3. Run the bot as usual; it reads the token from `.env` only.

## API Providers

### Birdeye (Primary)
- Token overview, market data, security
- OHLCV for charts
- Holder data
- First buyers / transactions
- Wallet PnL

### Helius (Forensics)
- Bundle detection (slot-based)
- Sniper identification (block 0/1)
- Fresh wallet detection
- Transaction history

## Scoring System

The scoring engine uses database-backed heuristics that can be adjusted without code changes:

| Category | Weight | Description |
|----------|--------|-------------|
| Market   | 20%    | Liquidity, volume, price action |
| Holder   | 20%    | Top 10 concentration, distribution |
| Dev      | 20%    | Dev holdings, sell behavior |
| Sniper   | 20%    | Block 0 snipers, bundled wallets |
| Social   | 10%    | Website, Twitter, Telegram |
| Whale    | 10%    | Large holder behavior |

## License

MIT
