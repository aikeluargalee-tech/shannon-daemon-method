"""P22.2 BTC ATH & Crash Early-Warning audit & live timer module."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional


def _evaluate_10d_window(daily_candles: List[Dict[str, object]], idx: int) -> Dict[str, object]:
    """Evaluate day 1..10 close (-10%) and low (-17%) timing tests relative to idx."""
    day0 = daily_candles[idx]
    close0 = float(day0["close"])
    high0 = float(day0["high"])
    close_thresh = 0.90 * close0
    low_thresh = 0.83 * high0

    first_close_10_day: Optional[int] = None
    first_low_17_day: Optional[int] = None
    deepest_low = float("inf")
    deepest_low_day: Optional[int] = None

    max_offset = min(10, len(daily_candles) - 1 - idx)
    for d in range(1, max_offset + 1):
        c = daily_candles[idx + d]
        c_close = float(c["close"])
        c_low = float(c["low"])
        if first_close_10_day is None and c_close <= close_thresh:
            first_close_10_day = d
        if first_low_17_day is None and c_low <= low_thresh:
            first_low_17_day = d
        if c_low < deepest_low:
            deepest_low = c_low
            deepest_low_day = d

    full_10d = max_offset == 10
    close_timed = first_close_10_day is not None and 3 <= first_close_10_day <= 8
    deepest_17_hit = deepest_low_day is not None and deepest_low <= low_thresh
    low_timed = deepest_17_hit and deepest_low_day is not None and 4 <= deepest_low_day <= 9
    both_timed = close_timed and low_timed
    deepest_depth_pct = ((1.0 - (deepest_low / high0)) * 100.0) if (deepest_low_day is not None and high0 > 0) else 0.0

    return {
        "full_10d": full_10d,
        "observed_days": max_offset,
        "close_thresh": close_thresh,
        "low_thresh": low_thresh,
        "first_close_10_day": first_close_10_day,
        "first_low_17_day": first_low_17_day,
        "deepest_low": deepest_low if deepest_low_day is not None else None,
        "deepest_low_day": deepest_low_day,
        "deepest_depth_pct": round(deepest_depth_pct, 2),
        "close_timed": close_timed,
        "low_timed": low_timed,
        "both_timed": both_timed,
    }


def _rate(hits: int, total: int) -> Dict[str, object]:
    pct = round((hits / total) * 100.0, 1) if total > 0 else 0.0
    return {"hits": hits, "total": total, "pct": pct}


def analyze_ath_and_crash(
    daily_candles: List[Dict[str, object]],
    cutoff_date_utc: Optional[str] = None,
) -> Dict[str, object]:
    """Compute P22.2 ATH record days, historical base rates, and live 10-day timer."""
    if not daily_candles:
        raise ValueError("daily_candles cannot be empty")

    if cutoff_date_utc is not None:
        candles = [c for c in daily_candles if str(c["date_utc"]) <= cutoff_date_utc]
    else:
        candles = list(daily_candles)

    # Identify record days (excluding day 0 listing anchor)
    running_ath = float(candles[0]["high"])
    record_indices: List[int] = []
    prior_ath_by_idx: Dict[int, float] = {}

    for idx in range(1, len(candles)):
        h = float(candles[idx]["high"])
        if h > running_ath:
            prior_ath_by_idx[idx] = running_ath
            record_indices.append(idx)
            running_ath = h

    record_set = set(record_indices)
    records_by_year = Counter(str(candles[i]["date_utc"])[:4] for i in record_indices)

    # Historical 10-day timing tests across all eligible dates (>= 10 subsequent candles)
    rec_close_d3_8 = rec_low_d4_9 = rec_both = rec_eligible = 0
    oth_close_d3_8 = oth_low_d4_9 = oth_both = oth_eligible = 0

    for idx in range(1, len(candles) - 10):
        res = _evaluate_10d_window(candles, idx)
        if idx in record_set:
            rec_eligible += 1
            if res["close_timed"]:
                rec_close_d3_8 += 1
            if res["low_timed"]:
                rec_low_d4_9 += 1
            if res["both_timed"]:
                rec_both += 1
        else:
            oth_eligible += 1
            if res["close_timed"]:
                oth_close_d3_8 += 1
            if res["low_timed"]:
                oth_low_d4_9 += 1
            if res["both_timed"]:
                oth_both += 1

    # Return strictly below previous ATH (subsequent UTC days)
    ret_21d = 0
    ret_ever = 0
    closed_below_total = 0
    closed_below_ret_21d = 0
    closed_above_total = 0
    closed_above_ret_21d = 0
    took_over_1y = 0

    for idx in record_indices:
        old_high = prior_ath_by_idx[idx]
        d_close = float(candles[idx]["close"])
        closed_below = d_close < old_high
        if closed_below:
            closed_below_total += 1
        else:
            closed_above_total += 1

        first_return_offset: Optional[int] = None
        for j in range(idx + 1, len(candles)):
            if float(candles[j]["low"]) < old_high:
                first_return_offset = j - idx
                break

        if first_return_offset is not None:
            ret_ever += 1
            if first_return_offset <= 21:
                ret_21d += 1
                if closed_below:
                    closed_below_ret_21d += 1
                else:
                    closed_above_ret_21d += 1
            if first_return_offset > 365:
                took_over_1y += 1

    # Live ATH context & 10-day First-Week Flush Timer
    latest_idx = len(candles) - 1
    latest = candles[latest_idx]
    latest_ath_idx = record_indices[-1] if record_indices else 0
    latest_ath = candles[latest_ath_idx]
    latest_ath_price = float(latest_ath["high"])
    latest_ath_close = float(latest_ath["close"])
    days_since_ath = latest_idx - latest_ath_idx
    current_close = float(latest["close"])
    drawdown_pct = ((current_close / latest_ath_price) - 1.0) * 100.0 if latest_ath_price > 0 else 0.0

    # Deepest low since the latest ATH
    lows_since = candles[latest_ath_idx + 1 :] if latest_ath_idx < latest_idx else [latest]
    lowest_since_bar = min(lows_since, key=lambda c: float(c["low"]))
    lowest_since_price = float(lowest_since_bar["low"])
    max_drawdown_since_ath_pct = ((lowest_since_price / latest_ath_price) - 1.0) * 100.0

    # Cycle context: decline relative to 2021 ATH ($69,000)
    prev_cycle_high = 69000.0
    below_2021_ath_pct = ((lowest_since_price / prev_cycle_high) - 1.0) * 100.0

    timer_eval = _evaluate_10d_window(candles, latest_ath_idx)
    close_m10 = round(0.90 * latest_ath_close, 2)
    wick_m17 = round(0.83 * latest_ath_price, 2)
    wick_m44 = round(0.56 * latest_ath_price, 2)

    if days_since_ath <= 10:
        if timer_eval["close_timed"] or timer_eval["low_timed"]:
            warning_state = "ACTIVE"
            warning_reason = (
                f"Day {days_since_ath} post-ATH ({latest_ath['date_utc']}): "
                f"first-week flush threshold triggered inside danger window."
            )
        else:
            warning_state = "WATCH"
            warning_reason = (
                f"Day {days_since_ath} of 10-day post-ATH flush window "
                f"(watching -10% close ${close_m10:,.2f} on D3–8 and -17% wick ${wick_m17:,.2f} on D4–9)."
            )
    else:
        warning_state = "CLEAR"
        warning_reason = (
            f"{days_since_ath} days since last ATH ({latest_ath['date_utc']}); "
            f"10-day First-Week Flush timer is inactive."
        )

    crash_warning_active = warning_state == "ACTIVE"

    # Latest 5 ATH record days
    recent_records = []
    for idx in record_indices[-5:]:
        c = candles[idx]
        recent_records.append(
            {
                "date_utc": c["date_utc"],
                "old_high": round(prior_ath_by_idx[idx], 2),
                "new_high": round(float(c["high"]), 2),
                "close": round(float(c["close"]), 2),
                "closed_below_old_high": float(c["close"]) < prior_ath_by_idx[idx],
            }
        )

    as_of_dt = datetime.fromtimestamp(int(latest["close_time_ms"]) / 1000.0, tz=timezone.utc)
    return {
        "as_of_date_utc": latest["date_utc"],
        "as_of_utc": as_of_dt.strftime("%Y-%m-%d %H:%M UTC"),
        "total_daily_candles": len(candles),
        "total_record_days": len(record_indices),
        "records_by_year": dict(sorted(records_by_year.items())),
        "latest_ath": {
            "date_utc": latest_ath["date_utc"],
            "high": round(latest_ath_price, 2),
            "close": round(latest_ath_close, 2),
            "days_since": days_since_ath,
            "current_close": round(current_close, 2),
            "drawdown_pct": round(drawdown_pct, 2),
            "lowest_since_date_utc": lowest_since_bar["date_utc"],
            "lowest_since_price": round(lowest_since_price, 2),
            "max_drawdown_since_ath_pct": round(max_drawdown_since_ath_pct, 2),
            "lowest_vs_69k_pct": round(below_2021_ath_pct, 2),
        },
        "flush_timer": {
            "state": warning_state,
            "active": crash_warning_active,
            "reason": warning_reason,
            "armed": days_since_ath <= 10,
            "day_number": days_since_ath,
            "close_minus_10_level": close_m10,
            "wick_minus_17_level": wick_m17,
            "wick_minus_44_level": wick_m44,
            "first_close_10_day": timer_eval["first_close_10_day"],
            "first_low_17_day": timer_eval["first_low_17_day"],
            "deepest_low_day": timer_eval["deepest_low_day"],
            "deepest_depth_pct": timer_eval["deepest_depth_pct"],
        },
        "base_rates": {
            "record_days_eligible": rec_eligible,
            "other_days_eligible": oth_eligible,
            "first_10pct_close_d3_8": {
                "record": _rate(rec_close_d3_8, rec_eligible),
                "other": _rate(oth_close_d3_8, oth_eligible),
            },
            "deepest_17pct_low_d4_9": {
                "record": _rate(rec_low_d4_9, rec_eligible),
                "other": _rate(oth_low_d4_9, oth_eligible),
            },
            "both_timing_tests": {
                "record": _rate(rec_both, rec_eligible),
                "other": _rate(oth_both, oth_eligible),
            },
            "return_below_prior_ath": {
                "within_21d_all": _rate(ret_21d, len(record_indices)),
                "eventually_all": _rate(ret_ever, len(record_indices)),
                "took_over_1y_count": took_over_1y,
                "failed_daily_close_21d": _rate(closed_below_ret_21d, closed_below_total),
                "held_daily_close_21d": _rate(closed_above_ret_21d, closed_above_total),
            },
        },
        "recent_record_days": recent_records,
    }
