"""BTC Failed Breakout Strategy v1.0 (Shannon Daemon Method — P22.1) engine."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Tuple

DAY_MS = 86_400_000
H4_MS = 14_400_000
STEP_BTC = 0.00001
MIN_NOTIONAL_USDT = 10.0
MAX_ROTATION_DAYS = 21
RETEST_WINDOW_BARS = 6
MIN_RR_RATIO = 2.0
MAX_BTC_FRACTION = 0.10
MAX_SALE_USDT = 10_000.0
RISK_BUDGET_FRACTION = 0.005


def round_down_step(qty: float, step: float = STEP_BTC) -> float:
    """Floor quantity strictly down to the exchange step size."""
    if qty <= 0:
        return 0.0
    factor = round(1.0 / step)
    return math.floor(qty * factor + 1e-12) / factor


def format_dual_ts(ms: int) -> Dict[str, str]:
    """Format epoch ms explicitly in UTC and MYT (UTC+8)."""
    dt_utc = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
    dt_myt = dt_utc.astimezone(timezone(timedelta(hours=8)))
    return {
        "utc": dt_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "myt": dt_myt.strftime("%Y-%m-%d %H:%M MYT (UTC+8)"),
    }


def evaluate_worked_example_sizing(
    btc: float,
    usdt: float,
    A: float,
    M: float,
    R: float,
    S: float,
    fee: float = 0.0015,
    apply_step_rounding: bool = True,
) -> Dict[str, object]:
    """Compute exact v1.0 break-even, reward-to-risk ratio, and capped sale size."""
    B = S * ((1.0 - fee) ** 2)
    gain_per_btc = B - M
    risk_per_btc = R - B
    price_in_band = M < S < A
    positive_diffs = gain_per_btc > 0 and risk_per_btc > 0
    rr_ratio = (gain_per_btc / risk_per_btc) if risk_per_btc > 0 else None
    rr_ok = bool(positive_diffs and rr_ratio is not None and rr_ratio >= MIN_RR_RATIO)

    E = usdt + btc * S
    cap_10pct_btc = MAX_BTC_FRACTION * btc
    cap_10k_btc = (MAX_SALE_USDT / S) if S > 0 else 0.0
    cap_risk_btc = (RISK_BUDGET_FRACTION * E / risk_per_btc) if risk_per_btc > 0 else 0.0

    qty_raw = min(cap_10pct_btc, cap_10k_btc, cap_risk_btc) if (positive_diffs and S > 0) else 0.0
    qty_btc = round_down_step(qty_raw, STEP_BTC) if apply_step_rounding else qty_raw

    binding_cap = None
    if positive_diffs and S > 0:
        if cap_10k_btc <= cap_10pct_btc and cap_10k_btc <= cap_risk_btc:
            binding_cap = "10,000 USDT cap"
        elif cap_10pct_btc <= cap_10k_btc and cap_10pct_btc <= cap_risk_btc:
            binding_cap = "10% free BTC cap"
        else:
            binding_cap = "0.5% E / (R - B) risk cap"

    gross_usdt = qty_btc * S
    net_proceeds_usdt = gross_usdt * (1.0 - fee)
    min_notional_ok = gross_usdt >= MIN_NOTIONAL_USDT and qty_btc > 0
    valid = bool(price_in_band and rr_ok and min_notional_ok)

    planned_gain_usdt = qty_btc * gain_per_btc if positive_diffs else 0.0
    planned_risk_usdt = qty_btc * risk_per_btc if positive_diffs else 0.0

    return {
        "A": round(A, 2),
        "M": round(M, 2),
        "R": round(R, 2),
        "S": round(S, 2),
        "fee": fee,
        "B": round(B, 2),
        "gain_per_btc": round(gain_per_btc, 2),
        "risk_per_btc": round(risk_per_btc, 2),
        "rr_ratio": round(rr_ratio, 4) if rr_ratio is not None else None,
        "price_in_band": price_in_band,
        "positive_diffs": positive_diffs,
        "rr_ok": rr_ok,
        "E": round(E, 2),
        "cap_10pct_btc": round(cap_10pct_btc, 6),
        "cap_10k_btc": round(cap_10k_btc, 6),
        "cap_risk_btc": round(cap_risk_btc, 6),
        "binding_cap": binding_cap,
        "qty_raw_btc": round(qty_raw, 8),
        "qty_btc": round(qty_btc, 5) if apply_step_rounding else qty_btc,
        "btc_remaining": round(btc - qty_btc, 8),
        "gross_usdt": round(gross_usdt, 2),
        "net_proceeds_usdt": round(net_proceeds_usdt, 2),
        "planned_gain_usdt": round(planned_gain_usdt, 2),
        "planned_risk_usdt": round(planned_risk_usdt, 2),
        "min_notional_ok": min_notional_ok,
        "valid": valid,
    }


def simulate_buyback_outcome(
    btc_start: float,
    qty_sold: float,
    net_proceeds_usdt: float,
    buyback_price: float,
    fee: float = 0.0015,
) -> Dict[str, float]:
    """Compute final BTC and value difference vs holding at a given buyback price."""
    net_btc_bought = net_proceeds_usdt * (1.0 - fee) / buyback_price
    final_btc = (btc_start - qty_sold) + net_btc_bought
    btc_diff = final_btc - btc_start
    value_diff_usdt = btc_diff * buyback_price
    return {
        "buyback_price": round(buyback_price, 2),
        "net_btc_bought": round(net_btc_bought, 8),
        "final_btc": round(final_btc, 8),
        "btc_diff": round(btc_diff, 8),
        "value_diff_usdt": round(value_diff_usdt, 2),
    }


def evaluate_retest_window(
    window_bars: List[Dict[str, object]],
    A: float,
    M: float,
    breakout_high: float,
) -> Dict[str, object]:
    """Evaluate up to 6 completed 4h candles following a failed daily breakout.

    Cancellation ALWAYS takes priority over a valid retest signal, including
    on the candidate retest candle itself.
    """
    bars = window_bars[:RETEST_WINDOW_BARS]
    high_so_far = breakout_high
    checked = []

    for idx, bar in enumerate(bars, start=1):
        b_high = float(bar["high"])
        b_low = float(bar["low"])
        b_close = float(bar["close"])
        b_vol = float(bar["volume"])
        tbs = bar.get("taker_buy_share")

        high_so_far = max(high_so_far, b_high)
        entry = {
            "bar_num": idx,
            "open_time_utc": bar.get("open_time_utc"),
            "high": b_high,
            "low": b_low,
            "close": b_close,
            "volume": b_vol,
            "taker_buy_share": round(float(tbs), 4) if tbs is not None else None,
            "outcome": "WAIT",
        }

        if b_vol <= 0 or tbs is None:
            entry["outcome"] = "CANCEL_DATA"
            checked.append(entry)
            return {
                "state": "CANCELLED",
                "reason": f"Bar {idx}: missing/zero volume data",
                "retest_index": None,
                "retest_bar": None,
                "R": high_so_far,
                "bars_checked": checked,
            }

        if b_close >= A:
            entry["outcome"] = "CANCEL_RECLAIM"
            checked.append(entry)
            return {
                "state": "CANCELLED",
                "reason": f"Bar {idx}: closed at/above A ({b_close:.2f} >= {A:.2f})",
                "retest_index": None,
                "retest_bar": None,
                "R": high_so_far,
                "bars_checked": checked,
            }

        if b_low <= M:
            entry["outcome"] = "CANCEL_MEAN"
            checked.append(entry)
            return {
                "state": "CANCELLED",
                "reason": f"Bar {idx}: touched M or lower ({b_low:.2f} <= {M:.2f})",
                "retest_index": None,
                "retest_bar": None,
                "R": high_so_far,
                "bars_checked": checked,
            }

        if b_high >= A and b_close < A and float(tbs) < 0.50:
            entry["outcome"] = "VALID_RETEST"
            checked.append(entry)
            return {
                "state": "VALID_RETEST",
                "reason": f"Bar {idx}: reached >= A, closed < A, taker-buy {float(tbs) * 100:.1f}% < 50%",
                "retest_index": idx - 1,
                "retest_bar": bar,
                "R": high_so_far,
                "bars_checked": checked,
            }

        checked.append(entry)

    if len(bars) < RETEST_WINDOW_BARS:
        return {
            "state": "PENDING",
            "reason": f"Waiting ({len(bars)}/{RETEST_WINDOW_BARS} completed 4h bars)",
            "retest_index": None,
            "retest_bar": None,
            "R": high_so_far,
            "bars_checked": checked,
        }

    return {
        "state": "CANCELLED",
        "reason": f"Expired: no valid failed retest within {RETEST_WINDOW_BARS} completed 4h bars",
        "retest_index": None,
        "retest_bar": None,
        "R": high_so_far,
        "bars_checked": checked,
    }


def check_buyback_exit(
    post_sale_bars: List[Dict[str, object]],
    sale_time_ms: int,
    R: float,
    M: float,
    prev_bar_before_sale: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Check the 3 prioritized buyback exit rules sequentially across post-sale 4h bars.

    Priority 1: Completed 4h candle closes >= R (thesis invalidated).
    Priority 2: 21 calendar days elapsed since sale_time_ms.
    Priority 3: A post-sale 4h candle trades <= M, then a later 4h candle closes
                above the immediately preceding candle's high with taker-buy > 50%.
    """
    touched_m_index: Optional[int] = None
    expiry_ms = sale_time_ms + MAX_ROTATION_DAYS * DAY_MS

    for i, bar in enumerate(post_sale_bars):
        close_ms = int(bar["close_time_ms"])
        b_low = float(bar["low"])
        b_close = float(bar["close"])
        tbs = bar.get("taker_buy_share")

        # Priority 1: Rally resumes (close >= R)
        if b_close >= R:
            return {
                "triggered": True,
                "priority": 1,
                "reason": "RALLY_RESUMES",
                "trigger_index": i,
                "trigger_bar": bar,
                "touched_m": touched_m_index is not None,
            }

        # Priority 2: 21 calendar days elapsed
        # Using +1 because Binance close_time_ms ends at ...999 ms
        if (close_ms + 1) >= expiry_ms:
            return {
                "triggered": True,
                "priority": 2,
                "reason": "TIME_EXPIRY_21D",
                "trigger_index": i,
                "trigger_bar": bar,
                "touched_m": touched_m_index is not None,
            }

        # Priority 3: Confirmed bounce after touching M on an earlier post-sale candle
        if touched_m_index is not None and i > touched_m_index:
            prev_bar = post_sale_bars[i - 1]
            prev_high = float(prev_bar["high"])
            if tbs is not None and float(bar["volume"]) > 0 and b_close > prev_high and float(tbs) > 0.50:
                return {
                    "triggered": True,
                    "priority": 3,
                    "reason": "CONFIRMED_BOUNCE",
                    "trigger_index": i,
                    "trigger_bar": bar,
                    "touched_m": True,
                }

        # Record touch of M for subsequent candles only (touch alone is never enough)
        if touched_m_index is None and b_low <= M:
            touched_m_index = i

    return {
        "triggered": False,
        "priority": None,
        "reason": None,
        "trigger_index": None,
        "trigger_bar": None,
        "touched_m": touched_m_index is not None,
    }


def _compute_reference_levels(daily_candles: List[Dict[str, object]], idx: int) -> Tuple[float, float]:
    """Compute frozen A (max prior high) and M (20-day SMA of prior closes) excluding idx."""
    prior_high = max(float(c["high"]) for c in daily_candles[:idx])
    prior_20_closes = [float(c["close"]) for c in daily_candles[idx - 20 : idx]]
    sma20 = sum(prior_20_closes) / 20.0
    return prior_high, sma20


def find_candidate_breakout_days(daily_candles: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Return all UTC daily candles satisfying the v1.0 failed-breakout day rule."""
    candidates: List[Dict[str, object]] = []
    if len(daily_candles) <= 20:
        return candidates

    running_ath = max(float(c["high"]) for c in daily_candles[:20])
    for idx in range(20, len(daily_candles)):
        day = daily_candles[idx]
        A = running_ath
        M = sum(float(c["close"]) for c in daily_candles[idx - 20 : idx]) / 20.0
        ext_level = 1.10 * M

        d_high = float(day["high"])
        d_close = float(day["close"])
        is_record = d_high > A
        extended = d_high >= ext_level
        failed_close = M < d_close < A

        if is_record and extended and failed_close:
            candidates.append(
                {
                    "idx": idx,
                    "date_utc": str(day["date_utc"]),
                    "open_time_ms": int(day["open_time_ms"]),
                    "close_time_ms": int(day["close_time_ms"]),
                    "A": A,
                    "M": M,
                    "ext_10_level": ext_level,
                    "high": d_high,
                    "close": d_close,
                    "low": float(day["low"]),
                }
            )

        if d_high > running_ath:
            running_ath = d_high
    return candidates


def evaluate_live_state(
    daily_candles: List[Dict[str, object]],
    h4_candles: List[Dict[str, object]],
    crash_warning_active: bool,
    data_health: Dict[str, object],
    portfolio_btc: float = 1.0,
    portfolio_usdt: float = 46000.0,
    fee: float = 0.0015,
    paper_state: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Evaluate live P22.1 Failed Breakout Strategy v1.0 dashboard state."""
    if len(daily_candles) < 21:
        raise ValueError("Need at least 21 completed daily candles")

    latest_idx = len(daily_candles) - 1
    latest_day = daily_candles[latest_idx]
    A, M = _compute_reference_levels(daily_candles, latest_idx)
    ext_10_level = 1.10 * M

    d_high = float(latest_day["high"])
    d_close = float(latest_day["close"])
    d_low = float(latest_day["low"])

    # Also compute forward-looking levels for the NEXT UTC day (including latest_day)
    next_A = max(A, d_high)
    next_M = sum(float(c["close"]) for c in daily_candles[-20:]) / 20.0
    next_ext_10 = 1.10 * next_M

    gate1_breakout = d_high > A and d_high >= ext_10_level
    gate2_failed_close = M < d_close < A
    daily_setup_hit = gate1_breakout and gate2_failed_close

    # Distance of latest close from prior ATH and next ATH
    dist_to_A_pct = ((d_close / next_A) - 1.0) * 100.0 if next_A > 0 else 0.0
    dist_to_M_pct = ((d_close / next_M) - 1.0) * 100.0 if next_M > 0 else 0.0
    high_vs_ext_pct = ((d_high / ext_10_level) - 1.0) * 100.0 if ext_10_level > 0 else 0.0

    # Retest window evaluation (only if latest completed UTC day was a failed breakout day)
    retest_result = None
    live_sizing = None
    if daily_setup_hit:
        next_day_open_ms = int(latest_day["open_time_ms"]) + DAY_MS
        window_bars = [b for b in h4_candles if int(b["open_time_ms"]) >= next_day_open_ms][:RETEST_WINDOW_BARS]
        retest_result = evaluate_retest_window(window_bars, A=A, M=M, breakout_high=d_high)
        if retest_result["state"] == "VALID_RETEST" and retest_result["retest_bar"] is not None:
            rt_bar = retest_result["retest_bar"]
            S_est = float(rt_bar["close"])
            live_sizing = evaluate_worked_example_sizing(
                btc=portfolio_btc,
                usdt=portfolio_usdt,
                A=A,
                M=M,
                R=float(retest_result["R"]),
                S=S_est,
                fee=fee,
            )

    paper_state = paper_state or {}
    consecutive_losses = int(paper_state.get("consecutive_btc_losses", 0))
    active_rotation = paper_state.get("active_rotation")
    data_ok = bool(data_health.get("ok", True))

    # Determine overall status
    status = "HOLD"
    status_reason = "No failed breakout above prior ATH on the latest completed UTC daily candle."
    if active_rotation:
        status = "ROTATION_ACTIVE"
        status_reason = "Paper rotation active; monitoring 3 buyback exit conditions and 21-day clock."
    elif consecutive_losses >= 2:
        status = "PAUSED"
        status_reason = f"Paused after {consecutive_losses} consecutive BTC-losing rotations (manual review required)."
    elif not data_ok:
        status = "BLOCKED_DISRUPTION"
        status_reason = "Data integrity warning active; new sales blocked and pending setups cancelled."
    elif crash_warning_active:
        status = "BLOCKED_DISRUPTION"
        status_reason = "P22.2 Crash Warning is ACTIVE; new sales blocked per Section 4 disruption rule."
    elif daily_setup_hit:
        if retest_result and retest_result["state"] == "VALID_RETEST":
            if live_sizing and live_sizing["valid"]:
                status = "SETUP_READY"
                status_reason = "Failed daily breakout + failed 4h retest confirmed and risk check passed."
            else:
                status = "HOLD"
                status_reason = "Failed retest occurred, but price/reward-to-risk check did not pass."
        elif retest_result and retest_result["state"] == "CANCELLED":
            status = "HOLD"
            status_reason = f"Retest cancelled: {retest_result['reason']}"
        else:
            status = "RETEST_WINDOW"
            status_reason = "Daily breakout failed below A; watching next 6 completed 4h candles for weak retest."
    elif d_high > A and d_close >= A:
        status = "HOLD"
        status_reason = f"Breakout held: closed at/above prior A ({d_close:,.2f} >= {A:,.2f}). Hold core BTC."
    elif d_high >= ext_10_level and not (d_high > A):
        status = "WATCH"
        status_reason = f"High extended >= 10% above 20d SMA ({ext_10_level:,.2f}), but below prior ATH ({A:,.2f})."

    # Build 5-step rule checklist
    checklist = [
        {
            "step": 1,
            "name": "Freeze A (prior ATH) & M (20d SMA)",
            "state": "PASS",
            "detail": f"Candidate day {latest_day['date_utc']}: A = ${A:,.2f}, M = ${M:,.2f} (next day: A = ${next_A:,.2f}, M = ${next_M:,.2f})",
        },
        {
            "step": 2,
            "name": "Daily failed breakout (High > A, ≥ 1.10×M, M < Close < A)",
            "state": "PASS" if daily_setup_hit else ("FAIL" if d_high > A and d_close >= A else "WAIT"),
            "detail": f"High ${d_high:,.2f} vs A ${A:,.2f} & 1.10×M ${ext_10_level:,.2f}; Close ${d_close:,.2f} (Low ${d_low:,.2f})",
        },
        {
            "step": 3,
            "name": "4h failed retest (within 6 bars, taker-buy < 50%, no cancel)",
            "state": (
                "PASS"
                if (retest_result and retest_result["state"] == "VALID_RETEST")
                else ("FAIL" if (retest_result and retest_result["state"] == "CANCELLED") else ("WAIT" if daily_setup_hit else "N/A"))
            ),
            "detail": retest_result["reason"] if retest_result else "Armed only after a failed daily breakout close.",
        },
        {
            "step": 4,
            "name": "Price & risk check (M < S < A, R:R ≥ 2:1, sizing caps)",
            "state": (
                "PASS"
                if (live_sizing and live_sizing["valid"])
                else ("FAIL" if (live_sizing and not live_sizing["valid"]) else "N/A")
            ),
            "detail": (
                f"B = ${live_sizing['B']:,.2f}, R:R = {live_sizing['rr_ratio']} : 1, Sell = {live_sizing['qty_btc']} BTC"
                if live_sizing
                else "Requires valid 4h failed retest first. Default caps: min(10% BTC, $10,000, 0.5%·E/(R−B))."
            ),
        },
        {
            "step": 5,
            "name": "Buyback exit & 21-day clock",
            "state": "WAIT" if active_rotation else "N/A",
            "detail": (
                "Monitoring P1: 4h close ≥ R | P2: 21d expiry | P3: dip ≤ M then close > prev 4h high w/ taker-buy > 50%."
                if active_rotation
                else "No active paper rotation. Net proceeds stay isolated from untouched USDT reserve when active."
            ),
        },
    ]

    # Recent 6 completed 4h candles with dual UTC / MYT timestamps
    recent_h4_formatted = []
    for bar in h4_candles[-8:]:
        open_dual = format_dual_ts(int(bar["open_time_ms"]))
        close_dual = format_dual_ts(int(bar["close_time_ms"]) + 1)
        tbs = bar.get("taker_buy_share")
        recent_h4_formatted.append(
            {
                "open_utc": open_dual["utc"],
                "close_utc": close_dual["utc"],
                "close_myt": close_dual["myt"],
                "open": round(float(bar["open"]), 2),
                "high": round(float(bar["high"]), 2),
                "low": round(float(bar["low"]), 2),
                "close": round(float(bar["close"]), 2),
                "volume": round(float(bar["volume"]), 2),
                "taker_buy_share_pct": round(float(tbs) * 100.0, 2) if tbs is not None else None,
            }
        )

    worked_example = evaluate_worked_example_sizing(
        btc=1.0, usdt=46000.0, A=162000.0, M=145000.0, R=165000.0, S=160000.0, fee=0.0015
    )

    return {
        "status": status,
        "status_reason": status_reason,
        "latest_daily_candle": {
            "date_utc": latest_day["date_utc"],
            "open_time_utc": latest_day["open_time_utc"],
            "close_myt": format_dual_ts(int(latest_day["close_time_ms"]) + 1)["myt"],
            "open": round(float(latest_day["open"]), 2),
            "high": round(d_high, 2),
            "low": round(d_low, 2),
            "close": round(d_close, 2),
            "volume": round(float(latest_day["volume"]), 2),
            "taker_buy_share_pct": (
                round(float(latest_day["taker_buy_share"]) * 100.0, 2)
                if latest_day.get("taker_buy_share") is not None
                else None
            ),
        },
        "levels_candidate_day": {
            "A": round(A, 2),
            "M": round(M, 2),
            "ext_10_level": round(ext_10_level, 2),
            "high_vs_ext_10_pct": round(high_vs_ext_pct, 2),
        },
        "levels_next_day": {
            "A": round(next_A, 2),
            "M": round(next_M, 2),
            "ext_10_level": round(next_ext_10, 2),
            "dist_to_A_pct": round(dist_to_A_pct, 2),
            "dist_to_M_pct": round(dist_to_M_pct, 2),
        },
        "gates": {
            "daily_breakout": gate1_breakout,
            "daily_failed_close": gate2_failed_close,
            "daily_setup_hit": daily_setup_hit,
            "crash_warning_clear": not crash_warning_active,
            "data_health_ok": data_ok,
            "not_paused": consecutive_losses < 2,
        },
        "retest": retest_result,
        "live_sizing": live_sizing,
        "worked_example_ref": worked_example,
        "checklist": checklist,
        "recent_h4": recent_h4_formatted,
        "paper_state": {
            "consecutive_btc_losses": consecutive_losses,
            "active_rotation": active_rotation,
            "journal": paper_state.get("journal", []),
        },
    }


def run_historical_backtest(
    daily_candles: List[Dict[str, object]],
    get_h4_window: Callable[[int, int], List[Dict[str, object]]],
    btc_start: float = 1.0,
    usdt_start: float = 46000.0,
    fee: float = 0.0015,
    delay_bars: int = 0,
    ignore_pause: bool = False,
) -> Dict[str, object]:
    """Chronologically backtest exact P22.1 v1.0 rules using candle-open simulation fills."""
    candidates = find_candidate_breakout_days(daily_candles)
    trades: List[Dict[str, object]] = []
    skipped_reasons: Dict[str, int] = {}

    btc_bal = btc_start
    usdt_reserve = usdt_start  # Always untouched
    consecutive_losses = 0
    paused_at_trade_count = 0
    busy_until_ms = -1
    last_episode_end_ms = -1
    valid_retests = 0
    passed_risk_checks = 0
    episode_dates: List[str] = []

    def _inc_skip(key: str) -> None:
        skipped_reasons[key] = skipped_reasons.get(key, 0) + 1

    for cand in candidates:
        cand_open_ms = int(cand["open_time_ms"])
        cand_close_ms = int(cand["close_time_ms"])
        next_day_open_ms = cand_open_ms + DAY_MS

        if next_day_open_ms <= busy_until_ms:
            _inc_skip("rotation_already_active")
            continue

        # Fetch 4h window spanning retest (1 day) + up to 24 days for buyback + delay buffer
        window_end_ms = next_day_open_ms + 27 * DAY_MS
        bars = get_h4_window(next_day_open_ms, window_end_ms)
        if not bars:
            _inc_skip("missing_4h_data")
            continue

        retest_bars = [b for b in bars if int(b["open_time_ms"]) >= next_day_open_ms][:RETEST_WINDOW_BARS]
        rt = evaluate_retest_window(
            retest_bars,
            A=float(cand["A"]),
            M=float(cand["M"]),
            breakout_high=float(cand["high"]),
        )
        if rt["state"] != "VALID_RETEST":
            _inc_skip(f"retest_{rt['state'].lower()}")
            continue

        valid_retests += 1
        rt_bar = rt["retest_bar"]
        assert rt_bar is not None
        rt_open_ms = int(rt_bar["open_time_ms"])

        # Find the fill bar index after retest close (next bar open, shifted by delay_bars)
        after_rt_bars = [b for b in bars if int(b["open_time_ms"]) > rt_open_ms]
        if len(after_rt_bars) <= delay_bars:
            _inc_skip("incomplete_entry_fill_bar")
            continue

        entry_bar = after_rt_bars[delay_bars]
        S = float(entry_bar["open"])
        R = float(rt["R"])
        A = float(cand["A"])
        M = float(cand["M"])
        sale_time_ms = int(entry_bar["open_time_ms"])

        sizing = evaluate_worked_example_sizing(
            btc=btc_bal,
            usdt=usdt_reserve,
            A=A,
            M=M,
            R=R,
            S=S,
            fee=fee,
            apply_step_rounding=True,
        )
        if not sizing["valid"]:
            if not sizing["price_in_band"]:
                _inc_skip("price_outside_M_A")
            elif not sizing["rr_ok"]:
                _inc_skip("rr_below_2")
            else:
                _inc_skip("below_min_notional")
            continue

        passed_risk_checks += 1
        would_be_paused = (not ignore_pause) and (consecutive_losses >= 2)
        if would_be_paused:
            paused_at_trade_count += 1
            # Still log it as a hypothetical record without modifying live equity

        # Evaluate buyback exits on bars strictly starting from entry_bar (formed after sale open)
        # Per spec: "Only use candles formed after the sale for the buyback signal."
        post_sale_bars = [b for b in bars if int(b["open_time_ms"]) >= sale_time_ms]
        exit_info = check_buyback_exit(post_sale_bars, sale_time_ms=sale_time_ms, R=R, M=M)

        if not exit_info["triggered"]:
            _inc_skip("open_or_missing_exit")
            continue

        trig_idx = int(exit_info["trigger_index"])
        fill_idx = trig_idx + 1 + delay_bars
        if fill_idx >= len(post_sale_bars):
            _inc_skip("incomplete_exit_fill_bar")
            continue

        exit_bar = post_sale_bars[fill_idx]
        buyback_price = float(exit_bar["open"])
        exit_time_ms = int(exit_bar["open_time_ms"])

        qty_sold = float(sizing["qty_btc"])
        net_proceeds = float(sizing["net_proceeds_usdt"])
        outcome = simulate_buyback_outcome(
            btc_start=btc_bal,
            qty_sold=qty_sold,
            net_proceeds_usdt=net_proceeds,
            buyback_price=buyback_price,
            fee=fee,
        )
        btc_delta = outcome["btc_diff"]
        btc_delta_pct = (btc_delta / btc_bal) * 100.0 if btc_bal > 0 else 0.0
        days_in_usdt = round((exit_time_ms - sale_time_ms) / DAY_MS, 2)

        # Group rally episodes separated by > 30 days
        if last_episode_end_ms < 0 or (cand_close_ms - last_episode_end_ms) > 30 * DAY_MS:
            episode_dates.append(str(cand["date_utc"]))
        last_episode_end_ms = exit_time_ms

        entry_dual = format_dual_ts(sale_time_ms)
        exit_dual = format_dual_ts(exit_time_ms)

        if btc_delta < 0:
            consecutive_losses += 1
        else:
            consecutive_losses = 0

        btc_bal = outcome["final_btc"]
        busy_until_ms = exit_time_ms

        trades.append(
            {
                "breakout_date_utc": cand["date_utc"],
                "entry_utc": entry_dual["utc"],
                "entry_myt": entry_dual["myt"],
                "exit_utc": exit_dual["utc"],
                "exit_myt": exit_dual["myt"],
                "A": round(A, 2),
                "M": round(M, 2),
                "R": round(R, 2),
                "S": round(S, 2),
                "B": sizing["B"],
                "rr_ratio": sizing["rr_ratio"],
                "qty_sold_btc": qty_sold,
                "net_proceeds_usdt": net_proceeds,
                "buyback_price": round(buyback_price, 2),
                "exit_priority": exit_info["priority"],
                "exit_reason": exit_info["reason"],
                "days_in_usdt": days_in_usdt,
                "btc_delta": outcome["btc_diff"],
                "btc_delta_pct": round(btc_delta_pct, 4),
                "value_diff_usdt": outcome["value_diff_usdt"],
                "end_btc": outcome["final_btc"],
                "would_be_paused": would_be_paused,
            }
        )

    wins = sum(1 for t in trades if t["btc_delta"] > 0)
    losses = sum(1 for t in trades if t["btc_delta"] < 0)
    net_btc_delta = btc_bal - btc_start
    net_btc_pct = (net_btc_delta / btc_start) * 100.0 if btc_start > 0 else 0.0
    worst_trade_pct = min((t["btc_delta_pct"] for t in trades), default=0.0)
    best_trade_pct = max((t["btc_delta_pct"] for t in trades), default=0.0)
    total_days_in_usdt = round(sum(t["days_in_usdt"] for t in trades), 2)
    max_shortfall_btc = min((t["end_btc"] - btc_start for t in trades), default=0.0)
    max_shortfall_btc = min(0.0, max_shortfall_btc)

    return {
        "execution_mode": "candle_open_simulation",
        "fee_per_leg": fee,
        "delay_bars": delay_bars,
        "candidate_breakout_days": len(candidates),
        "valid_retests": valid_retests,
        "passed_risk_checks": passed_risk_checks,
        "trades_executed": len(trades),
        "distinct_rally_episodes": len(episode_dates),
        "episode_dates_utc": episode_dates,
        "wins": wins,
        "losses": losses,
        "start_btc": btc_start,
        "end_btc": round(btc_bal, 8),
        "net_btc_delta": round(net_btc_delta, 8),
        "net_btc_pct": round(net_btc_pct, 4),
        "worst_trade_btc_pct": round(worst_trade_pct, 4),
        "best_trade_btc_pct": round(best_trade_pct, 4),
        "max_shortfall_vs_hold_btc": round(max_shortfall_btc, 8),
        "total_days_in_usdt": total_days_in_usdt,
        "paused_rule_would_trigger": paused_at_trade_count,
        "skipped_reasons": skipped_reasons,
        "trades": trades,
    }
