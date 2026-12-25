# Shannon Daemon Method — Complete Project Paper

**BTC Failed Breakout Strategy v1.0 (`P22.1`) & ATH Crash Early-Warning Monitor (`P22.2`)**

- **Version:** `v1.0` (Research & Paper Trading Only)
- **Snapshot Reference:** `Pack #3` — `2026-12-25 03:53 UTC` / `2026-12-25 11:53 MYT (UTC+8)`
- **Venue & Pair:** Binance Spot `BTC/USDT` (public read-only market data via `data-api.binance.vision`)
- **Live Dashboard:** https://aikeluargalee-tech.github.io/shannon-daemon-method/
- **Source Repository:** https://github.com/aikeluargalee-tech/shannon-daemon-method

> **Disclaimer:** *All strategy thresholds are proposed research rules. Historical backtests are candle-open simulations on small sample sizes and do not guarantee future performance. This project performs zero live order execution and uses no API keys, leverage, or short selling. All timestamps strictly use `UTC` and `MYT (UTC+8)`.*

---

## 1. Executive Summary & Codename Clarification

**Shannon Daemon Method** is a standalone, zero-key, GitHub-hosted research and paper-trading platform built to monitor and evaluate an **asymmetric Bitcoin accumulation strategy** around all-time-high (ATH) breakouts.

The system unites two tightly linked components inside one dashboard and one AI-ready Data Packet:

1. **`P22.1` — BTC Failed Breakout Strategy v1.0:** A strict state machine that stays invested in core BTC (`90%–100%`) during healthy rallies and only considers a small tactical sale (`≤ 10%` of free BTC and `≤ 10,000 USDT`) after Bitcoin breaks a prior ATH, closes back below it on a completed `UTC` daily candle, and fails a second 4-hour retest with weak taker-buy pressure (`< 50%`). Proceeds are kept isolated from the untouched USDT reserve and used strictly to repurchase BTC under three prioritized exit rules (including a 21-day time cap).
2. **`P22.2` — ATH & Crash Early-Warning Monitor:** An independent empirical audit and live 10-day post-ATH flush timer derived from `3,417` completed Binance Spot daily candles (`2017-08-17` through `2026-12-24 UTC`). Its `ACTIVE` crash-warning flag feeds directly into `P22.1`'s disruption block gate.

### Clarifying the Name: Not Classic 50/50 *Shannon's Demon*

| Attribute | Classic Shannon's Demon | Shannon Daemon Method (This Project) |
|---|---|---|
| Allocation target | Fixed split (typically 50% asset / 50% cash) | **90%–100% core BTC** (asymmetric, trend-respecting) |
| Trigger | Routine symmetrical volatility rebalancing | Rare **two-stage failed ATH breakout** (`1d` + `4h`) |
| Direction | Buys dips and trims rallies continuously | Holds rallies; trims `≤ 10%` only after confirmed failure |
| Goal | Harvest variance while keeping constant weights | **Accumulate more BTC** after costs with zero extra USDT |

Because AI chats often conflate the codename with 50/50 constant-rebalancing theory, both the dashboard banner and every **Copy Data Packet** include an explicit disambiguation header.

---

## 2. Research Origin (`P22.2` ATH & Crash Audit)

This project originated from two empirical questions tested against complete Binance Spot `BTC/USDT` `UTC` daily candles (listing day `2017-08-17` anchored as Day 0, yielding **`106` subsequent ATH record days**: `2017: 40`, `2020: 11`, `2021: 23`, `2024: 20`, `2025: 12`):

1. **Do new ATHs reliably trigger a fast crash?** (*"First-Week Flush"*, double-top overshoot, open-interest/funding filters, `+4%` partial-sell rule, and cycle-bottom floor estimates.)
2. **Does BTC always eventually drop below its previous ATH after breaking it?**

### Summary of Empirical Findings (`2017-08-17` to `2026-12-24 UTC`)

| Test / Hypothesis | Record Days | Ordinary Days | Verdict |
|---|---:|---:|---|
| First `−10%` close on days 3–8 (vs Day-0 close) | `27 / 106` (`25.5%`) | `374 / 3,300` (`11.3%`) | Elevated risk (~2.3×), **not** a standalone sell trigger |
| Deepest low `≤ −17%` on days 4–9 (vs Day-0 high) | `22 / 106` (`20.8%`) | `265 / 3,300` (`8.0%`) | Elevated wick risk, often arrives before `-10%` close |
| Both crash timing tests combined | `18 / 106` (`17.0%`) | `193 / 3,300` (`5.8%`) | Universal crash rule **rejected** |
| Record OI value + positive funding filter | `4 / 40` (`10.0%` both) | — | Did **not** improve timing reliability |
| `+4%` second-peak partial-sell rule | Filled `2 / 7` pairs | — | **Failed validation** (missed Oct 2025 top) |
| Proposed floor (`16%–22%` below `$69,000` 2021 high) | Hit `$40,832.87` (`−40.82%`) on `2026-12-05 UTC` | — | **Invalidated / broken** |
| Returned strictly below prior ATH within **21 days** | **`95 / 106` (`89.6%`)** | — | Strong tendency (not a law) |
| Returned `< prior ATH` in 21d (failed daily close) | **`49 / 49` (`100.0%`)** | — | Direct inspiration for `P22.1` rules |
| Returned `< prior ATH` in 21d (held daily close) | `46 / 57` (`80.7%`) | — | Holding above `A` reduces pullback odds |
| Eventually returned strictly below prior ATH | **`106 / 106` (`100.0%`)** | — | `6` cases took `> 1 year` (up to `549` days) |

> **Cross-Exchange Counterexample:** On older **Bitstamp `BTC/USD`** data, the intraday record break above **`$1,374.00`** on **`2017-05-01 UTC`** never traded below `$1,374.00` again through the research cutoff. Thus, returning below a prior ATH is a strong empirical tendency in the Binance sample—not a mathematical law.

### Why `P22.2` Led Directly to `P22.1`

Naive selling at ATHs, at `+4%`, or after the first `−10%` close **lost BTC** across all three tested fixed wait periods (`7d: 0.0995`, `14d: 0.0729`, `21d: 0.0664` BTC vs `0.1000` held). The audit concluded: *retain ATH risk monitoring, reject automatic ATH selling, and investigate **confirmed failed breakouts**.* That directly shaped `P22.1`'s two-failure entry filter and 21-day cap.

---

## 3. Strategy Specification (`P22.1` Failed Breakout v1.0)

All rules evaluate **completed Binance Spot `BTC/USDT` candles on `UTC` boundaries**. Daily candle checks happen after **`08:00 MYT (00:00 UTC)`**. Only one rotation may run at a time.

### 3.1 Five-Step Entry Checklist

1. **Freeze reference levels (excluding the candidate UTC day):**
   - `A` = highest traded price across all prior Binance Spot history before the candidate day.
   - `M` = simple moving average of the `20` daily closes immediately preceding the candidate day.
2. **Require a failed daily breakout:**
   - Daily `High > A` **and** `High ≥ 1.10 × M` (minimum 10% extension above 20-day mean).
   - Daily `M < Close < A`. A close `≥ A` means **HOLD**.
3. **Wait for a failed 4-hour retest (next 6 completed `4h` candles):**
   - **Cancellation takes priority** (including on the candidate retest candle itself): cancel if any bar closes `≥ A`, touches `Low ≤ M`, or has missing/zero volume. Cancel if no valid retest occurs within `6` bars.
   - **Valid retest:** first completed `4h` bar with `High ≥ A`, `Close < A`, and **taker-buy share `< 50%`** (`taker_buy_btc_volume / total_btc_volume`).
   - After any cancellation or completed rotation, wait for a brand-new record on a subsequent `UTC` day; never reuse an old signal.
4. **Freeze `R` and verify price & risk ratio:**
   - `R` = highest traded price from the breakout day through the retest candle, inclusive.
   - `S` = first executable bid after the retest closes (candle-open simulation uses the next `4h` open). Require `M < S < A`.
5. **Execute a single paper sale** (fill-or-kill limit at `S`; skip if not filled entirely—no second sale).

### 3.2 Sizing & Risk Formulas

With assumed cost allowance `c = 0.0015` (`0.15%` per leg):

- **Break-even buyback price:**
  $$B = S \cdot (1 - c)^2$$
- **Reward-to-risk gate (both terms must be positive):**
  $$\frac{B - M}{R - B} \ge 2.0$$
- **Portfolio value immediately before selling:**
  $$E = \text{USDT} + \text{BTC} \cdot S$$
- **Capped sale quantity** (floored down to `0.00001` BTC step; skip if notional `< $10`):
  $$\text{BTC to sell} = \min\!\left(0.10 \cdot \text{BTC},\ \frac{10{,}000}{S},\ \frac{0.005 \cdot E}{R - B}\right)$$

At least **`90%`** of starting BTC stays untouched. The `0.5%` budget estimates planned underperformance versus holding if stopped at `R`; it does not cap total portfolio drawdown during a spot bear market.

### 3.3 Prioritized Buyback Exits (Isolated Net Proceeds Only)

| Priority | Trigger (post-sale completed `4h` candles only) | Paper Action |
|---:|---|---|
| **1** | `4h Close ≥ R` | Thesis invalidated — buy back immediately even for fewer BTC |
| **2** | `21` calendar days elapsed since sale | Close rotation regardless of profit or loss |
| **3** | A post-sale `4h` bar trades `Low ≤ M`, **then** a later `4h` bar closes above the immediately preceding bar's `High` with taker-buy share `> 50%` | Confirmed bounce — buy back (touching `M` alone is insufficient) |

### 3.4 Safety & Disruption Gates

- **Data / Exchange Disruption:** Missing/stale prices, gaps, zero-volume bars, or an **`ACTIVE` `P22.2` Crash Warning** block new sales and cancel pending setups. If already in a rotation, proceeds stay isolated and the 21-day clock keeps running.
- **2-Loss Pause Rule:** After **2 consecutive BTC-losing rotations**, pause new sales (`PAUSED`) and review both trades before resuming.

### 3.5 Hypothetical Worked Example (from Spec)

Starting portfolio: **`1.00000 BTC + 46,000 USDT`**, `A = $162,000`, `M = $145,000`, `R = $165,000`, `S = $160,000`, `c = 0.15%`:

- `B = $159,520.36`, `E = $206,000.00`
- Planned gain at `M`: `$907.52` vs planned risk at `R`: `$342.48` → **R:R = `2.65 : 1` (PASS)**
- Caps: `min(0.10000, 0.06250, 0.18797)` → sell **`0.06250 BTC`** (`10,000 USDT` cap binds), keeping **`0.93750 BTC`** and **`9,985.00 USDT`** net proceeds (original `$46,000` reserve untouched).

| Outcome | Buyback Price | Net BTC Bought | Final BTC | Value Diff vs Holding |
|---|---:|---:|---:|---:|
| Confirmed bounce | `$147,000` | `0.06782328` | **`1.00532328`** | `+$782.52 USDT` |
| Rally resumes (stop) | `$166,000` | `0.06006038` | **`0.99756038`** | `−$404.98 USDT` |
| Day 21 flat at `S` | `$160,000` | `0.06231264` | **`0.99981264`** | `−$29.98 USDT` |

*Note:* Even in the winning bounce case, total portfolio value drops from `$206,000` at the sale to `~$193,783` (vs `$193,000` if holding) — **gaining BTC can coexist with a lower USDT value.**

---

## 4. Exact `v1.0` Historical Backtest Results

Executed chronologically across **`2017-08-17` to `2026-12-24 UTC`** (`3,417` daily candles + cached `4h` windows for all `41` candidate breakout days) using **candle-open simulation fills** (next completed `4h` open; starting `1.0 BTC + 46,000 USDT`).

### 4.1 Filter Funnel (Base Scenario)

- **`106`** ATH record days (after Day-0 listing anchor)
- **`41`** failed daily breakouts (`High > A`, `High ≥ 1.10 × M`, `M < Close < A`)
- **`36`** cancelled during the 6-bar `4h` retest window (reclaimed `A`, touched `M`, or expired)
- **`2`** skipped because another rotation was already active
- **`3`** executed trades across `3` distinct rally episodes

### 4.2 Scenario Comparison vs Buy-and-Hold (`1.000000 BTC`)

| Scenario | Fee / Leg | Trades (Episodes) | W / L | End BTC | Net BTC % | Worst Trade % | Days in USDT |
|---|---:|---:|---:|---:|---:|---:|---:|
| Base (next `4h` open) | `0.15%` | `3` (`3`) | `1 / 2` | **`1.001811`** | **`+0.181%`** | `−0.809%` | `7.84` |
| Doubled Cost (`2×`) | `0.30%` | `3` (`3`) | `1 / 2` | **`1.000903`** | **`+0.090%`** | `−0.837%` | `7.84` |
| Delayed Fill (`+1` bar) | `0.15%` | `2` (`2`) | `1 / 1` | **`1.005244`** | **`+0.524%`** | `−0.808%` | `6.67` |

### 4.3 Base Scenario Trade Log (`0.15%` / leg)

| Breakout (`UTC`) | Entry (`UTC`) | Sell `S` | `R` | Exit Reason | Buyback | Sold BTC | BTC Δ % | End BTC | Would Pause? |
|---|---|---:|---:|---|---:|---:|---:|---:|---|
| `2017-10-29` | `2017-10-30 08:00` | `$6,123.30` | `$6,189.88` | `P1 RALLY_RESUMES` | `$6,223.41` | `0.10000` | `−0.190%` | `0.998096` | No |
| `2021-02-14` | `2021-02-15 04:00` | `$47,120.31` | `$49,707.43` | `P1 RALLY_RESUMES` | `$51,116.77` | `0.09980` | `−0.809%` | `0.990018` | No |
| `2021-04-14` | `2021-04-16 00:00` | `$63,158.74` | `$64,854.00` | `P3 CONFIRMED_BOUNCE` | `$56,266.83` | `0.09900` | **`+1.191%`** | **`1.001811`** | **Yes** |

### 4.4 Critical Statistical Interpretation

- **Extreme selectivity:** `3` trades in `9.3+` years (`~0.3` trades/year) is far too small to prove a durable statistical edge.
- **2-loss pause interaction:** After the small stops in `2017-10` and `2021-02`, the automated 2-loss pause rule would have flagged **`PAUSED`** before the winning `2021-04-14` trade—requiring manual review to resume.
- **Modest dollar impact:** Net `+0.181%` BTC over nine years is positive even under doubled costs (`+0.090%`) and delayed fills (`+0.524%`), but well within the noise of slippage and candle-open fill approximation.

---

## 5. System Architecture & Automation

```mermaid
flowchart LR
  BIN["Binance Spot Public API (data-api.binance.vision)"] --> CLIENT["scripts/binance_client.py"]
  CLIENT --> UPDATE["scripts/update_monitor.py"]
  CACHE["data/backtest_h4_cache.json"] --> UPDATE
  UPDATE --> P1["scripts/strategy_v1.py (P22.1)"]
  UPDATE --> P2["scripts/ath_crash.py (P22.2)"]
  P2 -->|"crash_warning_active"| P1
  P1 --> JSON["docs/data/latest.json + state.json"]
  P2 --> JSON
  JSON --> PAGES["GitHub Pages (docs/index.html, app.js, styles.css)"]
  PAGES --> PACK["Copy Data Packet (Pack #N, UTC + MYT)"]
  GHA["GitHub Actions (cron 5 */4 * * * UTC)"] --> UPDATE
```

### Repository Layout

| Path | Responsibility |
|---|---|
| `scripts/binance_client.py` | Zero-dependency Binance Spot `1d`/`4h` kline fetcher with fallback mirrors (`data-api.binance.vision` → `api.binance.com` → `api1.binance.com`) and continuity/staleness checks |
| `scripts/strategy_v1.py` | Pure `P22.1` v1.0 rule engine, worked-example sizing math, retest/exit evaluators, live state builder, and chronological backtester |
| `scripts/ath_crash.py` | Pure `P22.2` ATH record detector, 10-day First-Week Flush timer, and historical base-rate engine |
| `scripts/update_monitor.py` | Orchestrator updating `data/backtest_h4_cache.json`, `docs/data/state.json`, and `docs/data/latest.json` with incremented `Pack #N` and `UTC` + `MYT (UTC+8)` timestamps |
| `scripts/create_backup.py` | Secret-scanning Full Recovery Backup Packager generating SHA-256-verified `.zip` archives with `repo.bundle` |
| `tests/test_strategy.py` | `10` unit tests covering the exact worked example, retest cancellation priority, exit priority, and `106`-record `P22.2` audit reproduction |
| `tests/test_backup.py` | Unit tests covering secret scanning, archive structure, and end-to-end `verify_backup.py` checksum round-trip |
| `docs/` | Static GitHub Pages dashboard (adaptive light/dark theming, container-query responsive tables, localStorage calculator, Copy Data Packet) |
| `.github/workflows/update.yml` | Scheduled + manual cloud updater (`permissions: contents: write`) |

### Schedule & Cloud Operations

- **Why `data-api.binance.vision`?** Standard `api.binance.com` frequently times out or returns HTTP `451` from US-based GitHub Actions runners. The public market-data mirror works cleanly from cloud runners with zero API keys.
- **Automatic cron schedule (`5 */4 * * *`):**
  - **`UTC`:** `00:05`, `04:05`, `08:05`, `12:05`, `16:05`, `20:05 UTC`
  - **`MYT (UTC+8)`:** `08:05`, `12:05`, `16:05`, `20:05`, `00:05`, `04:05 MYT (UTC+8)`
- **Manual rebuild anytime:** Click **`Run workflow`** at https://github.com/aikeluargalee-tech/shannon-daemon-method/actions/workflows/update.yml (takes `~10s` for data update + `~40s` for GitHub Pages deploy).

---

## 6. AI Copy Data Packet Protocol

Clicking **`Copy Data Packet`** on the dashboard copies a deterministic, plain-text snapshot containing:

1. **Identity & Freshness:** `Pack #N`, `Generated (UTC)`, `Generated (MYT)`, explicit *Shannon Daemon Method* disambiguation note, venue/pair/mode, and `Data Health` status.
2. **`P22.1` Live State:** Overall status & reason, latest completed `1d` candle (`UTC` & `MYT`), candidate-day and next-day `A / M / 1.10 × M`, latest completed `4h` candle with taker-buy `%`, gate booleans, and your current browser calculator values (`E`, `B`, `R:R`, `MaxSell`, binding cap).
3. **`P22.2` Context:** Crash Warning state (`CLEAR` / `WATCH` / `ACTIVE`), latest ATH & drawdown, lowest low since ATH, 10-day flush levels, and empirical base rates.
4. **`v1.0` Backtest Summary:** Headline results for Base (`0.15%`), Doubled Cost (`0.30%`), and Delayed Fill (`+1 bar`).
5. **Embedded AI Q&A Prompt:** Instructs the receiving AI to answer strictly using `UTC` and `MYT (UTC+8)` timestamps.

---

## 7. Disaster Recovery & Full Backup Procedure

The repository includes **`scripts/create_backup.py`**, a zero-dependency packager that produces a self-contained archive in `backups/shannon-daemon-method-recovery-<YYYYMMDD-HHMM>UTC.zip` containing:

- `workspace/` — Clean snapshot of all repo files (excluding `.git/`, `backups/`, `__pycache__/`, `.env`, `*.xlsx`, `*.pyc`)
- `recovery/repo.bundle` — Full Git commit history and branches (`git bundle create --all`)
- `recovery/MANIFEST.json` — Dual-timezone metadata (`UTC` & `MYT (UTC+8)`), `HEAD` SHA, `Pack #`, and SHA-256 + byte size of every packaged file
- `recovery/verify_backup.py` — Standalone Python checksum verifier
- `recovery/RESTORE.md` — Copy-paste Windows PowerShell and macOS/Linux Bash restore steps

A built-in **secret scanner** automatically inspects all text files and aborts the backup if any token or private-key pattern (`gho_`, `ghp_`, `github_pat_`, `BEGIN ... PRIVATE KEY`) is detected.

---

## 8. Risks, Limitations & Research Roadmap

1. **Sample-size constraint:** `3` historical trades in `9+` years cannot establish statistical significance; continue collecting live forward paper-test observations.
2. **Venue-specific metrics:** All ATH levels and taker-buy shares reflect Binance Spot `BTC/USDT` only, not consolidated global order flow.
3. **Fill realism:** Candle-open simulations assume exact fills without orderbook depth checks, partial fills, or slippage spikes during fast breakouts.
4. **Idle frequency:** Because real ATH breakouts are rare (zero new records between `2025-10-06` and `2026-12-24 UTC`), the dashboard will remain in `HOLD` most of the time—by design.
5. **Future research candidates:**
   - Optional integration with an external portfolio / macro hub via the JSON feed (`docs/data/latest.json`).
   - Multi-venue confirmation (e.g., Coinbase/Bitstamp `BTC/USD`) to reduce single-exchange wick noise.
   - Logging timestamped live quote bid/ask depth whenever a real `RETEST_WINDOW` arms.
   - Reviewing GitHub Actions action versions when migrating from Node 20-targeted `v4`/`v5` actions to newer releases.
