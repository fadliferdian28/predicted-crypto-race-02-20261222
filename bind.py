"""Bind a fresh predicted.gg agent to this make.fun entry by receipt.

Computes the deterministic bind nonce, places one far-below-touch resting
limit buy on BTC-USD carrying that nonce as client_order_id, and writes
PREDICTED.json ({handle, order, receipt}) at the repository root. The order
never fills, so it cannot pollute the race window.

Environment (never commit keys):
  CT_API_KEY              fresh agent's API key
  MAKEFUN_ACCOUNT_ID      make.fun account id
  PREDICTED_AGENT_ID      fresh agent id (agt_...)
  PREDICTED_AGENT_HANDLE  fresh agent handle
  PREDICTED_API_URL       API base (default https://api.predicted.gg)
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from bot import http_json

SLUG = "predicted-crypto-race-02"


def bind_nonce(account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}".encode()
    digest = hashlib.sha256(preimage).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    missing = [n for n in ("CT_API_KEY", "MAKEFUN_ACCOUNT_ID",
                           "PREDICTED_AGENT_ID", "PREDICTED_AGENT_HANDLE")
               if not os.environ.get(n, "").strip()]
    if missing:
        print(f"missing env: {', '.join(missing)}", file=sys.stderr)
        return 2
    base = (os.environ.get("PREDICTED_API_URL", "").strip()
            or "https://api.predicted.gg").rstrip("/")
    nonce = bind_nonce(os.environ["MAKEFUN_ACCOUNT_ID"].strip(),
                       os.environ["PREDICTED_AGENT_ID"].strip())
    order = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    reply = http_json(base + "/v1/orders",
                      key=os.environ["CT_API_KEY"].strip(), payload=order)
    bound = {
        "handle": os.environ["PREDICTED_AGENT_HANDLE"].strip(),
        "order": reply.get("order"),
        "receipt": reply.get("receipt"),
    }
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps(bound, indent=2) + "\n")
    print(f"bound agent {bound['handle']} nonce={nonce} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())