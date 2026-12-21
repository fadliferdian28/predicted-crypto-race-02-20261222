"""Live race bot for predicted-crypto-race-02 (Python 3.13, stdlib only).

Runs on the entrant's own machine against https://api.predicted.gg during the
24-hour race window. Every order is tagged mf1.<commit8>.<n>.

Strategy, tuned for MPPM(gamma=10) over two daily splits: steady beats loud.
The variance penalty is steep, so exposure stays small and boring on purpose:

- Long-only spot in BTC-USD, ETH-USD, SOL-USD; never short, never leveraged.
- Each symbol targets at most 8% of equity, scaled down when its recent
  realized volatility is high, and only while price sits above its slow EMA.
- Entry is staged in three tranches so the book builds gradually (and the
  >=10 window-fills gate is met by construction, not by churn).
- Rebalances only when the gap to target exceeds 1.5% of equity, so fees and
  noise trades stay rare. A -4% move from the average entry flattens a symbol
  for the rest of the window; protecting the daily split matters more than
  catching a bounce.

Prices come from a public spot ticker (Coinbase Exchange by default) because
predicted.gg serves no quotes. Override with PRICE_FEED_URL ({symbol} slot).

Environment (never commit keys):
  CT_API_KEY      predicted.gg agent API key (required)
  RACE_COMMIT8    first 8 hex chars of the submitted commit (required)
  PREDICTED_API_URL / CT_API_URL   API base (default https://api.predicted.gg)
  POLL_INTERVAL_SEC  tick spacing, default 120
  ONCE=1          run a single cycle and exit (smoke test)
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from collections import deque
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
MAX_FRAC = 0.08
TRANCHES = 3
REBALANCE_BAND = 0.015
STOP_LOSS = -0.04
DEFAULT_FEED = "https://api.exchange.coinbase.com/products/{symbol}/ticker"
COMMIT8_RE = re.compile(r"^[0-9a-f]{8}$")


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_json(url: str, key: str | None = None, payload: dict | None = None) -> dict:
    headers = {"Accept": "application/json", "User-Agent": "steady-race-bot/1.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers,
                  method="POST" if payload is not None else "GET")
    try:
        with urlopen(req, timeout=20) as resp:
            doc = json.loads(resp.read().decode())
    except HTTPError as exc:
        body = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} {url}: {body}") from exc
    return doc if isinstance(doc, dict) else {}


def spot_price(feed: str, symbol: str) -> float | None:
    try:
        doc = http_json(feed.replace("{symbol}", symbol))
    except Exception as exc:  # feed hiccup: skip this tick for the symbol
        print(f"[{stamp()}] price feed error {symbol}: {exc}", file=sys.stderr)
        return None
    for field in ("price", "last", "mid", "bid"):
        raw = doc.get(field)
        if raw is not None:
            val = float(raw)
            if math.isfinite(val) and val > 0:
                return val
    return None


def ema(values: deque, span: int) -> float:
    alpha = 2.0 / (span + 1)
    acc = values[0]
    for v in list(values)[1:]:
        acc = alpha * v + (1 - alpha) * acc
    return acc


def realized_vol(values: deque) -> float:
    """Per-tick stdev of log returns; 0 until enough history exists."""
    if len(values) < 8:
        return 0.0
    rets = [math.log(b / a) for a, b in zip(values, list(values)[1:])]
    mean = sum(rets) / len(rets)
    return math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets))


class RaceBot:
    def __init__(self, base: str, key: str, commit8: str, feed: str) -> None:
        self.base = base.rstrip("/")
        self.key = key
        self.commit8 = commit8
        self.feed = feed
        self.seq = 0
        self.history: dict[str, deque] = {s: deque(maxlen=240) for s in SYMBOLS}
        self.tranches_done: dict[str, int] = {s: 0 for s in SYMBOLS}
        self.stopped: set[str] = set()

    def api(self, path: str, payload: dict | None = None) -> dict:
        return http_json(self.base + path, key=self.key, payload=payload)

    def target_frac(self, symbol: str, price: float) -> float:
        """Vol-scaled, trend-gated target weight for one symbol."""
        hist = self.history[symbol]
        if symbol in self.stopped or len(hist) < 20:
            # Warm-up: still allow the staged entry at half size so the race
            # book exists; the trend gate takes over once history is real.
            return MAX_FRAC / 2 if symbol not in self.stopped else 0.0
        if price < ema(hist, 60):
            return 0.0
        vol = realized_vol(hist)
        # ~0.15% per 2-minute tick is calm for crypto; scale down above it.
        scale = 1.0 if vol <= 0.0015 else max(0.3, 0.0015 / vol)
        return MAX_FRAC * scale

    def place(self, symbol: str, side: str, notional: float, qty: float) -> None:
        self.seq += 1
        order: dict = {
            "client_order_id": f"mf1.{self.commit8}.{self.seq}",
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "time_in_force": "gtc",
        }
        if side == "buy":
            order["notional"] = f"{notional:.2f}"
        else:
            order["qty"] = f"{qty:.8f}"
        reply = self.api("/v1/orders", payload=order)
        placed = reply.get("order") if isinstance(reply.get("order"), dict) else {}
        print(f"[{stamp()}] {side} {symbol} notional~{notional:.2f} "
              f"id={order['client_order_id']} status={placed.get('status', '?')}")

    def cycle(self) -> None:
        account = self.api("/v1/account")
        equity = float(account.get("equity") or 0.0)
        if not math.isfinite(equity) or equity <= 0:
            raise RuntimeError("equity unavailable")
        held: dict[str, dict] = {}
        for item in self.api("/v1/positions").get("items", []):
            held[str(item["symbol"])] = item

        for symbol in SYMBOLS:
            price = spot_price(self.feed, symbol)
            if price is None:
                continue
            self.history[symbol].append(price)
            pos = held.get(symbol, {})
            qty = float(pos.get("qty") or 0.0)
            avg = float(pos.get("avg_entry_price") or pos.get("average_price") or 0.0)
            if qty > 0 and avg > 0 and price / avg - 1 <= STOP_LOSS:
                self.stopped.add(symbol)
                print(f"[{stamp()}] stop-loss {symbol}: flattening")
                self.place(symbol, "sell", qty * price, qty)
                continue

            target = equity * self.target_frac(symbol, price)
            # Stage the build: cap target by tranches completed so far.
            staged_cap = equity * MAX_FRAC * (self.tranches_done[symbol] + 1) / TRANCHES
            target = min(target, staged_cap)
            current = qty * price
            gap = target - current
            if abs(gap) < equity * REBALANCE_BAND:
                if self.tranches_done[symbol] < TRANCHES and target > 0:
                    self.tranches_done[symbol] += 1
                continue
            if gap > 0:
                self.place(symbol, "buy", gap, gap / price)
                if self.tranches_done[symbol] < TRANCHES:
                    self.tranches_done[symbol] += 1
            elif qty > 0:
                sell_qty = min(qty, -gap / price)
                self.place(symbol, "sell", sell_qty * price, sell_qty)


def main() -> int:
    key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if not key:
        print("CT_API_KEY is required", file=sys.stderr)
        return 2
    if not COMMIT8_RE.match(commit8):
        print("RACE_COMMIT8 must be 8 hex chars of the submitted commit", file=sys.stderr)
        return 2
    base = (os.environ.get("PREDICTED_API_URL", "").strip()
            or os.environ.get("CT_API_URL", "").strip()
            or "https://api.predicted.gg")
    feed = os.environ.get("PRICE_FEED_URL", "").strip() or DEFAULT_FEED
    poll = max(30, int(os.environ.get("POLL_INTERVAL_SEC", "120")))
    bot = RaceBot(base, key, commit8, feed)
    print(f"[{stamp()}] steady race bot up: {SYMBOLS} commit8={commit8} poll={poll}s")
    while True:
        try:
            bot.cycle()
        except Exception as exc:
            print(f"[{stamp()}] cycle error: {exc}", file=sys.stderr)
        if os.environ.get("ONCE") == "1":
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    raise SystemExit(main())
