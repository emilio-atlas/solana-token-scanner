Here is the **Final, Locked-In Master To-Do List**.

I have added the **Jito/MEV** and **KOTH** features as **Phase 2** items. This allows you to give Cursor the full roadmap while ensuring it builds the critical "finder" logic first.

Copy and paste this entire block into Cursor.

---

### **Cursor Prompt: The "KeroScanner" Master Implementation Plan**

I am building a high-performance Pump.fun token scanner. We are locking in the feature set. Please implement the following **Phase 1 (Core)** and **Phase 2 (Execution)** upgrades.

---

### **PHASE 1: THE ANALYTIC CORE (Priority: High)**

#### **1. Database Schema Upgrades (PostgreSQL)**

Create a migration to add these columns/tables to support the new features:

* **`pf_wallet_stats` (PnL Tracking):** Add columns for `win_count` (sold > 2x), `loss_count` (sold < 0.5x), `scout_score` (calculated win rate), and `last_pnl_check_time`.
* **`pf_tokens` (Visuals & AI):** Add columns for `image_hash` (string), `concept_tags` (array of strings from CLIP), `ai_narrative_score` (0-10), `twitter_age_days` (int), and `is_duplicate_art` (boolean).
* **`pf_strategies` (Backtesting):** Create a table to log "Virtual Trades" with columns: `strategy_name`, `token_mint`, `entry_price`, `virtual_exit_price`, `pnl_percentage`.

#### **2. Visual Analysis Service (New Module)**

Create `app/services/visual_analysis.py`:

* **Duplicate Detector:** Use `imagehash` (dHash) to generate a fingerprint for every new mint. Compare it against the last 24h of mints. If distance < 10, flag as `is_duplicate_art`.
* **Concept Detector (Stub):** Create a placeholder for CLIP/ResNet analysis to classify images into buckets (e.g., "Pepe Variant", "Coin", "Pixel Art").
* **Trigger:** Call this service immediately in the `Ingest Service` background task.

#### **3. Scout PnL Tracker (The "Smart Money" Engine)**

Refactor `app/services/buyer_tracker.py` to add a "Lazy PnL" loop:

* **The Check:** Create a scheduled task (Celery/Asyncio) that runs 30 minutes after a token is flagged.
* **Data Source:** Use **Birdeye API** (`/defi/multi_price`) to fetch the current price.
* **Logic:**
* If `current_price > entry_price * 2`: Increment `win_count` for all early buyers.
* If `current_price < entry_price * 0.5`: Increment `loss_count`.


* **Optimization:** Only run this check for wallets that have >5 buys in the last 24h.

#### **4. Twitter Forensics (The "Waterfall" Scanner)**

Create `app/services/twitter_scanner.py`:

* **Lazy Loading:** Do NOT scan every token. Only scan if the token's initial "Velocity Score" > 8.
* **Integration:** Use Apify (or a scraper stub) to fetch the profile.
* **Heuristics:**
* **Age Check:** If account created < 48 hours ago → Penalty (-5 points).
* **Follower Audit:** If >10k followers but <5 likes/tweet → Flag as `botted`.
* **Bio Match:** Check if the bio link matches the token website.



#### **5. Multi-Strategy Manager (Refactor)**

Replace the current `ShortlistEngine` with a `StrategyManager` class:

* **Input:** Accepts the same live token data stream.
* **Configs:** Load a list of strategy dicts (e.g., "Aggressive", "Safe", "Sniper").
* **Execution:** Loop through all strategies for every token.
* If Strategy A says buy → Log to `pf_strategies` (Virtual Trade).
* If Strategy B (Production) says buy → Send Telegram Alert.



#### **6. AI Analyst (Async Worker)**

Create `app/services/ai_analyst.py`:

* **Trigger:** Listens for tokens that have *already* been shortlisted.
* **Job:** Sends the Token Name, Description, and OCR'd text to GPT-4o-mini.
* **Prompt:** "Does this token fit a current meta (e.g., Silver, Dogs)? Is the website generic or unique?"
* **Output:** Updates `ai_narrative_score` in the DB.

---

### **PHASE 2: EXECUTION & PREDICTION (Priority: Low / Future)**

#### **7. Jito / MEV Integration**

* **File:** `app/services/execution_engine.py`
* **Goal:** Prepare for auto-trading.
* **Task:** Create a wrapper for sending Jito bundles (transaction + tip) to avoid sandwich attacks and ensure inclusion in the next block.

#### **8. "King of the Hill" (KOTH) Predictor**

* **File:** `app/heuristics/curve_progress.py`
* **Goal:** Sniper logic for late-stage pumps.
* **Task:** Add a heuristic that specifically triggers when `bonding_curve_progress` crosses 80%, signaling an imminent migration to Raydium.

---

### **Config Updates (Hard Mode Defaults)**

* `VELOCITY_BURST_THRESHOLD`: 15 buys in 10 seconds.
* `BUNDLE_PENALTY`: -5 points if >50% of buys are identical amounts.
* `TWITTER_MIN_AGE_DAYS`: 30 days.
* `SCOUT_MIN_WIN_RATE`: 40% (Only follow wallets that actually win).