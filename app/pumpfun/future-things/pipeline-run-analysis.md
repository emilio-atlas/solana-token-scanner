# Pump.fun Pipeline Run Analysis (6‑minute test)

**Run:** 360s, Birdeye WebSocket ingest → Buyer tracker  
**Final summary (terminal 617168):**

| Metric | Value |
|--------|--------|
| **Ingest** | tokens_ingested=151, tokens_failed=0, deployers_seen=0 |
| **Birdeye WS** | 152 messages, 151 listing events, 0 errors, 0 reconnects |
| **Buyer tracker** | tokens_watched=151, tokens_completed=0, total_buys_tracked=253, scouts_discovered=3 |

---

## 1. Ingest (Birdeye WebSocket)

- **~2.5 new tokens/min** (151 in 6 min). No failed ingest; deployers_seen=0 is expected (not populated in Birdeye path).
- Creator + curve are resolved per token (Birdeye REST: token_creation_info + markets), so every watched token has a curve_address for polling.

**Conclusion:** Ingest is healthy and sufficient for the tracker.

---

## 2. Early buys and scouts

- **253 early buys** recorded (non-creator, for our mints).
- **3 scouts** discovered (tier: degen), i.e. wallets that crossed the early-buy threshold (e.g. scout_threshold_24h=8) during the run.
- Sample poll diagnostics:
  - `Poll: 5 tokens | 116 curve_sigs | 34 decoded_as_buy | 34 recorded (non-creator)`
  - `Poll: 20 tokens | 469 curve_sigs | 74 decoded_as_buy | 74 recorded (non-creator)`
- Decode rate: curve_sigs → decoded_as_buy is high where there’s activity; recorded ≈ decoded for our mints (creator filter working).

**Conclusion:** Buy decoding (including Buy/BuyExactSolIn/BuyExactTokenOut + inner instructions) and scout discovery are working as intended.

---

## 3. Why tokens_completed = 0

- **Watch window:** 5 minutes (300s). Tokens should move from “watched” to “completed” when `now > watch_until`.
- **Observed:** tokens_completed stayed 0 for the whole run.

**Cause: poll cycle cost.**  
Each poll cycle:

1. Builds `to_poll` = all tokens still in window and under max early buyers.
2. For **each** of those tokens: `get_signatures_for_address(curve, limit=50)` then up to **50** `get_transaction(sig)`.
3. So one cycle does **N × (1 + 50)** Helius calls for N tokens (e.g. 151 × 51 ≈ 7.7k calls per cycle).
4. With 151 tokens, one full cycle takes on the order of minutes (rate limits + latency), not 10s.
5. Poll interval is 10s, but the **next** cycle doesn’t start until the **current** one finishes. So in 6 minutes we effectively get at most one or two cycles, and the run exits before completing a full cycle that would process **expired** tokens (i.e. call `_complete_watch` for tokens past their 5‑minute window).

So **tokens_completed=0** is explained by: we never finished a poll cycle after the first tokens passed their 5‑minute window, because each cycle is too heavy.

**Implications:**

- Shortlist and “early buys complete” callback only run when we call `_complete_watch(mint)`. So in this run **no token reached shortlist scoring** (by design: we never completed any watch).
- To get completions and shortlist flow without changing logic, we need to either:
  - **Reduce work per cycle:** e.g. cap how many tokens we poll per cycle (e.g. 20–30), or poll fewer sigs per token (e.g. 20), and/or use batched `get_transaction` (if Helius supports it), or
  - **Increase poll interval** and accept slower updates, or
  - **Parallelize** per-token polling (e.g. semaphore-limited concurrency) so one “cycle” finishes in closer to 10–30s instead of minutes.

---

## 4. Recommendations

1. **Cap tokens per cycle**  
   e.g. poll at most 20–30 tokens per cycle (oldest or by `last_check`), so each cycle stays within ~1–2k RPC calls and finishes in a reasonable time. Remaining tokens get polled in following cycles.

2. **Batch or parallelize Helius calls**  
   Use `get_transactions_batch` (or similar) where possible; or poll multiple curves concurrently with a concurrency limit to avoid rate limits.

3. **Optional: complete on shutdown**  
   On `stop()`, mark all remaining watched tokens as expired and run `_complete_watch` for them so shortlist/completions are processed even when the run is stopped mid-cycle.

4. **Keep current logic**  
   Ingest, buy decoding, scout discovery, and DB writes are in good shape; the main bottleneck is poll-cycle width and RPC volume, not correctness.

---

## 5. Summary table

| Component | Status | Note |
|-----------|--------|------|
| Birdeye WS ingest | OK | 151 tokens, 0 failures |
| Creator + curve resolution | OK | All watched tokens have curve_address |
| Buy decoding | OK | 253 buys, multiple variants + inner ix |
| Scout discovery | OK | 3 degen scouts in 6 min |
| Watch completion / shortlist | Blocked | tokens_completed=0 due to cycle length; no token reached shortlist in this run |
