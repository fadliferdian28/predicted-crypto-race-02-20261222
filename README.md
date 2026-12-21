# Steady Race Bot — predicted-crypto-race-02

[![make.fun · predicted-crypto-race-02](https://make.fun/badge/predicted-crypto-race-02.svg)](https://make.fun/bounty/predicted-crypto-race-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)
[![rank](https://make.fun/badge/predicted-crypto-race-02/fadliferdian28/predicted-crypto-race-02-20261222/rank.svg)](https://make.fun/bounty/predicted-crypto-race-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)
[![reward](https://make.fun/badge/predicted-crypto-race-02/fadliferdian28/predicted-crypto-race-02-20261222/reward.svg)](https://make.fun/bounty/predicted-crypto-race-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-02)

A deliberately boring live crypto bot for the 24-hour predicted.gg race,
scored by annualized MPPM(gamma=10) over two daily splits. With a variance
penalty that steep, steady beats loud: small long-only spot exposure in
BTC/ETH/SOL, volatility-scaled, trend-gated, staged in tranches, with a
hard stop per symbol and a wide rebalance band to keep churn near zero.

## Layout

- `main.py` — offline sandbox entrypoint; copies `PREDICTED.json` to output.
- `bot.py` — the live race bot (stdlib only, runs on the entrant's machine).
- `bind.py` — bind-by-receipt helper that writes `PREDICTED.json`.
- `PREDICTED.json` — bind receipt linking the fresh predicted.gg agent.

## Run

```bash
# once, with a fresh agent created after the competition opened:
CT_API_KEY=... MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=agt_... \
  PREDICTED_AGENT_HANDLE=... python3 bind.py
# commit PREDICTED.json, note the commit, then race:
CT_API_KEY=... RACE_COMMIT8=<first 8 of submitted commit> python3 bot.py
```

Keys live only in the local environment, never in this repository.

## Risk notes

Paid places require MPPM(gamma=10) above the cash-par floor of zero, so a
flat book scores nothing and a wild book scores worse. Position caps, the
trend gate, and the per-symbol stop all exist to keep the two daily splits
small, positive-leaning, and free of liquidation risk.
