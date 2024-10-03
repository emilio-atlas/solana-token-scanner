"""
1-second OHLC reconstruction from raw transactions (ultra-fresh tokens).

Only used when token_age < 300 seconds. Builds 1s candles from Birdeye txs/token
for a "god-mode" flash chart. Limited to last 200 txs for speed.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

MAX_TXS_FOR_1S = 200
# Cap 1s chart to last N seconds so old tokens don't build 10k+ candles (slow + heavy)
MAX_1S_CANDLES = 300


def _price_from_tx(tx: dict[str, Any], token_address: str) -> float | None:
    """Extract token price from a swap tx. Prefer tokenPrice, then derive from to/from."""
    price = tx.get("tokenPrice") or tx.get("basePrice") or tx.get("quotePrice")
    if price is not None:
        try:
            return float(price)
        except (TypeError, ValueError):
            pass
    to_token = tx.get("to") or {}
    from_token = tx.get("from") or {}
    to_addr = (to_token.get("address") or "").strip()
    if to_addr and to_addr.lower() == token_address.lower():
        # They received token; price might be in nearestPrice
        p = to_token.get("nearestPrice") or to_token.get("price")
        if p is not None:
            try:
                return float(p)
            except (TypeError, ValueError):
                pass
    from_p = from_token.get("nearestPrice") or from_token.get("price")
    if from_p is not None:
        try:
            return float(from_p)
        except (TypeError, ValueError):
            pass
    return None


def _volume_from_tx(tx: dict[str, Any], token_address: str) -> float:
    """Token volume from tx (token amount in 'to' when it's our token)."""
    to_token = tx.get("to") or {}
    from_token = tx.get("from") or {}
    to_addr = (to_token.get("address") or "").strip()
    from_addr = (from_token.get("address") or "").strip()
    amt = 0.0
    if to_addr and to_addr.lower() == token_address.lower():
        u = to_token.get("uiAmount") or to_token.get("ui_amount")
        if u is not None:
            try:
                amt += float(u)
            except (TypeError, ValueError):
                pass
    if from_addr and from_addr.lower() == token_address.lower():
        u = from_token.get("uiAmount") or from_token.get("ui_amount")
        if u is not None:
            try:
                amt += float(u)
            except (TypeError, ValueError):
                pass
    return amt if amt > 0 else 0.0


def build_1s_ohlc_from_txs(
    txs: list[dict[str, Any]],
    token_address: str,
    creation_unix_time: int | float,
    max_txs: int = MAX_TXS_FOR_1S,
) -> list[dict[str, Any]]:
    """
    Build 1-second OHLC candles from raw swap transactions (fast, local only).

    - Only processes the last `max_txs` (default 200).
    - Buckets by integer second (blockUnixTime).
    - O/H/L/C from first/max/min/last price in that second; V = sum volume.
    - Returns list of dicts with unixTime, o, h, l, c, v (ChartGenerator format).

    Uses list comprehensions and simple loops for speed (no heavy deps).
    """
    if not txs or creation_unix_time <= 0:
        return []
    creation_ts = int(creation_unix_time)
    # Limit to last max_txs (txs are already sorted asc by time from Birdeye)
    use_txs = txs[-max_txs:] if len(txs) > max_txs else txs

    # Extract (second, price, volume) for valid prices only
    rows: list[tuple[int, float, float]] = []
    for tx in use_txs:
        t = tx.get("blockUnixTime") or tx.get("block_unix_time")
        if t is None:
            continue
        sec = int(t)
        if sec < creation_ts:
            continue
        price = _price_from_tx(tx, token_address)
        if price is None or price <= 0:
            continue
        vol = _volume_from_tx(tx, token_address)
        rows.append((sec, price, vol))

    if not rows:
        return []

    # Group by second: list of (price, volume) per second
    by_second: dict[int, list[tuple[float, float]]] = {}
    for sec, price, vol in rows:
        by_second.setdefault(sec, []).append((price, vol))

    # Build OHLC per second (sorted by second) — sparse, only seconds with trades
    sparse: list[dict[str, Any]] = []
    for sec in sorted(by_second.keys()):
        items = by_second[sec]
        prices = [p for p, _ in items]
        volumes = [v for _, v in items]
        o = prices[0]
        h = max(prices)
        l = min(prices)
        c = prices[-1]
        v = sum(volumes)
        sparse.append({
            "unixTime": sec,
            "o": o,
            "h": h,
            "l": l,
            "c": c,
            "v": v,
        })

    # Forward-fill: reindex to every second in range so chart has no gaps/floating wicks
    if not sparse:
        return []
    min_sec = sparse[0]["unixTime"]
    max_sec = sparse[-1]["unixTime"]
    by_sec: dict[int, dict[str, Any]] = {c["unixTime"]: c for c in sparse}
    last_close = None
    candles = []
    for sec in range(min_sec, max_sec + 1):
        if sec in by_sec:
            c = by_sec[sec].copy()
            last_close = c["c"]
            candles.append(c)
        elif last_close is not None:
            candles.append({
                "unixTime": sec,
                "o": last_close,
                "h": last_close,
                "l": last_close,
                "c": last_close,
                "v": 0.0,
            })
    # Cap to last N candles so old tokens (50 txs over hours) don't build 10k+ candles
    trimmed = 0
    if len(candles) > MAX_1S_CANDLES:
        trimmed = len(candles) - MAX_1S_CANDLES
        candles = candles[-MAX_1S_CANDLES:]
    msg = f"[MicroChart] Built {len(candles)} 1s candles from {len(rows)} txs"
    if trimmed:
        msg += f", trimmed {trimmed}"
    else:
        msg += f" (ffill: {len(candles) - len(sparse)} gaps)"
    logger.info(msg)
    return candles
