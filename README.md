# Shannon Daemon Method

**BTC Failed Breakout Strategy v1.0 (`P22.1`) & ATH Crash Early-Warning Monitor (`P22.2`)**

> **Codename clarification:** *Shannon Daemon Method* is a codename for this **asymmetric BTC failed-breakout rotation strategy (v1.0)** — it is **not** classic 50/50 constant-rebalancing Shannon's Demon. Read-only, paper trading only. No API keys, leverage, short selling, or live execution.

## Live Dashboard

- **GitHub Pages:** https://aikeluargalee-tech.github.io/shannon-daemon-method/
- **Features:**
  - Live `P22.1` state machine (`HOLD` / `WATCH` / `RETEST_WINDOW` / `SETUP_READY` / `ROTATION_ACTIVE` / `PAUSED` / `BLOCKED_DISRUPTION`), frozen `A`/`M`/`1.10×M` levels, 5-step rule checklist, and recent completed `4h` candles (with taker-buy share).
  - Simple browser-saved sizing calculator (default: `1 BTC + 46,000 USDT`, `0.15%` cost/leg) with toggle between **Live Levels** and the **Spec Example** (`A=162k, M=145k, R=165k, S=160k`).
  - Integrated `P22.2` ATH & Crash Early-Warning panel (10-day First-Week Flush timer + Binance historical base rates).
  - Exact `v1.0` historical backtest across 3 scenarios (**Base `0.15%`**, **Doubled Cost `0.30%`**, **Delayed Fill `+1 bar`**) — explicitly labeled as a candle-open simulation.
  - One-click **Copy Data Packet** button stamped with sequential **`Pack #N`**, **`UTC`**, and **`MYT (UTC+8)`** timestamps for AI Q&A.

## Update Schedule

GitHub Actions (`.github/workflows/update.yml`) runs every 4 hours, 5 minutes after each `UTC` 4-hour candle close:

- **`UTC`:** `00:05`, `04:05`, `08:05`, `12:05`, `16:05`, `20:05 UTC`
- **`MYT (UTC+8)`:** `08:05`, `12:05`, `16:05`, `20:05`, `00:05`, `04:05 MYT (UTC+8)`

Daily candle checks happen after **`08:00 MYT (00:00 UTC)`**.

## Run Locally

Python 3.10+ only (zero third-party packages):

```bash
python -m unittest discover -s tests -v
python scripts/update_monitor.py
```

Data is fetched from public Binance Spot market endpoints (`data-api.binance.vision` with fallbacks to `api.binance.com` and `api1.binance.com`). Historical `4h` windows for candidate breakout days are cached in `data/backtest_h4_cache.json`.

## Project Paper

- Full documentation: [`docs/PROJECT_PAPER.md`](docs/PROJECT_PAPER.md)

## Full Recovery Backup

Create a self-contained, SHA-256-verified recovery `.zip` (including full Git history in `recovery/repo.bundle`, secret scan, manifest, `verify_backup.py`, and `RESTORE.md`):

```bash
python scripts/create_backup.py
```

Output is written to `backups/shannon-daemon-method-recovery-<YYYYMMDD-HHMM>UTC.zip` (ignored by Git).

## Disclaimers

- **Paper trading only.** All strategy thresholds are research rules, not financial advice.
- Backtest results are **candle-open simulations** (next completed `4h` open), not guaranteed orderbook fills. Small sample sizes of ATH breakouts cannot establish a reliable trading edge.
