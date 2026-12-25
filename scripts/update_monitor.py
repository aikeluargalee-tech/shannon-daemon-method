"""Updater CLI: fetches public Binance BTCUSDT data and builds docs/data/latest.json."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from ath_crash import analyze_ath_and_crash
from binance_client import (
    INTERVAL_MS,
    check_candle_continuity,
    fetch_full_daily_history,
    fetch_klines_range,
    fetch_recent_h4,
)
from strategy_v1 import (
    evaluate_live_state,
    find_candidate_breakout_days,
    run_historical_backtest,
)

DOCS_DATA_DIR = ROOT / "docs" / "data"
CACHE_PATH = ROOT / "data" / "backtest_h4_cache.json"
STATE_PATH = DOCS_DATA_DIR / "state.json"
LATEST_PATH = DOCS_DATA_DIR / "latest.json"

DAY_MS = 86_400_000
MYT = timezone(timedelta(hours=8))


def _load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _compact_bar(bar: Dict[str, object]) -> List[object]:
    """Compact representation for git-friendly 4h backtest cache."""
    return [
        bar["open_time_ms"],
        bar["close_time_ms"],
        bar["open_time_utc"],
        bar["open"],
        bar["high"],
        bar["low"],
        bar["close"],
        bar["volume"],
        bar["taker_buy_share"],
    ]


def _expand_bar(arr: List[object]) -> Dict[str, object]:
    return {
        "open_time_ms": int(arr[0]),
        "close_time_ms": int(arr[1]),
        "open_time_utc": str(arr[2]),
        "open": float(arr[3]),
        "high": float(arr[4]),
        "low": float(arr[5]),
        "close": float(arr[6]),
        "volume": float(arr[7]),
        "taker_buy_share": float(arr[8]) if arr[8] is not None else None,
    }


def build_h4_cache_provider(
    daily_candles: List[Dict[str, object]],
    now_ms: int,
) -> tuple[Dict[str, List[List[object]]], bool, List[str]]:
    """Ensure 4h kline windows exist in cache for every candidate breakout day."""
    cache: Dict[str, List[List[object]]] = _load_json(CACHE_PATH, {})
    candidates = find_candidate_breakout_days(daily_candles)
    updated = False
    sources: List[str] = []

    for cand in candidates:
        key = str(cand["date_utc"])
        start_ms = int(cand["open_time_ms"]) + DAY_MS
        end_ms = start_ms + 27 * DAY_MS
        if start_ms >= now_ms:
            continue
        # Only re-fetch if missing OR if the cached window was incomplete while still inside end_ms
        existing = cache.get(key)
        expected_end_complete = end_ms <= now_ms
        if existing:
            last_close_ms = int(existing[-1][1])
            if not expected_end_complete and (now_ms - last_close_ms) > INTERVAL_MS["4h"] * 2:
                pass  # re-fetch to extend recent incomplete window
            else:
                continue

        bars, srcs = fetch_klines_range(
            interval="4h",
            start_time_ms=start_ms,
            end_time_ms=min(end_ms, now_ms),
            now_ms=now_ms,
            completed_only=True,
            sleep_sec=0.08,
        )
        for s in srcs:
            if s not in sources:
                sources.append(s)
        if bars:
            cache[key] = [_compact_bar(b) for b in bars]
            updated = True

    if updated:
        _save_json(CACHE_PATH, cache)
    return cache, updated, sources


def main() -> int:
    now_ms = int(time.time() * 1000)
    now_utc = datetime.fromtimestamp(now_ms / 1000.0, tz=timezone.utc)
    now_myt = now_utc.astimezone(MYT)

    print(f"[update] Fetching Binance BTCUSDT spot history at {now_utc.strftime('%Y-%m-%d %H:%M UTC')} / {now_myt.strftime('%Y-%m-%d %H:%M MYT (UTC+8)')}")
    daily_candles, daily_sources = fetch_full_daily_history(now_ms=now_ms)
    h4_recent, h4_sources = fetch_recent_h4(bars=60, now_ms=now_ms)

    daily_health = check_candle_continuity(daily_candles, "1d", now_ms=now_ms)
    h4_health = check_candle_continuity(h4_recent, "4h", now_ms=now_ms)
    health_issues = list(daily_health["issues"]) + list(h4_health["issues"])
    data_health = {
        "ok": len(health_issues) == 0,
        "status": "HEALTHY" if len(health_issues) == 0 else "WARNING",
        "issues": health_issues,
        "daily": daily_health,
        "h4": h4_health,
        "sources": sorted(set(daily_sources + h4_sources)),
    }

    # P22.2 ATH & Crash Early-Warning Monitor
    p22_2 = analyze_ath_and_crash(daily_candles)
    crash_warning_active = bool(p22_2["flush_timer"]["active"])

    # Load previous persistent state (pack# + paper-trading journal)
    prev_state = _load_json(
        STATE_PATH,
        {
            "pack_number": 0,
            "consecutive_btc_losses": 0,
            "active_rotation": None,
            "journal": [],
        },
    )
    pack_number = int(prev_state.get("pack_number", 0)) + 1

    # P22.1 Failed Breakout Strategy v1.0 live state
    p22_1 = evaluate_live_state(
        daily_candles=daily_candles,
        h4_candles=h4_recent,
        crash_warning_active=crash_warning_active,
        data_health=data_health,
        portfolio_btc=1.0,
        portfolio_usdt=46000.0,
        fee=0.0015,
        paper_state=prev_state,
    )

    # Cached 4h windows for candidate breakout days + exact v1.0 backtest (3 scenarios)
    h4_cache, cache_updated, cache_sources = build_h4_cache_provider(daily_candles, now_ms=now_ms)
    if cache_sources:
        data_health["sources"] = sorted(set(data_health["sources"] + cache_sources))

    def _get_h4_window(start_ms: int, end_ms: int) -> List[Dict[str, object]]:
        # Match cache entry by breakout date (start_ms - 1 day)
        b_dt = datetime.fromtimestamp((start_ms - DAY_MS) / 1000.0, tz=timezone.utc)
        key = b_dt.strftime("%Y-%m-%d")
        raw = h4_cache.get(key, [])
        return [_expand_bar(r) for r in raw if start_ms <= int(r[0]) <= end_ms]

    bt_base = run_historical_backtest(daily_candles, _get_h4_window, btc_start=1.0, usdt_start=46000.0, fee=0.0015, delay_bars=0)
    bt_double_cost = run_historical_backtest(daily_candles, _get_h4_window, btc_start=1.0, usdt_start=46000.0, fee=0.0030, delay_bars=0)
    bt_delayed = run_historical_backtest(daily_candles, _get_h4_window, btc_start=1.0, usdt_start=46000.0, fee=0.0015, delay_bars=1)

    payload = {
        "schema_version": "1.0",
        "brand": "Shannon Daemon Method",
        "codename_note": "Asymmetric BTC Failed-Breakout Rotation v1.0 (NOT classic 50/50 Shannon's Demon rebalancing)",
        "mode": "PAPER_TRADING_ONLY",
        "symbol": "BTCUSDT",
        "venue": "Binance Spot (public data)",
        "pack_number": pack_number,
        "generated_at_iso_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_utc": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "generated_at_myt": now_myt.strftime("%Y-%m-%d %H:%M MYT (UTC+8)"),
        "data_health": data_health,
        "p22_1": p22_1,
        "p22_2": p22_2,
        "backtest": {
            "range_start_utc": daily_candles[0]["date_utc"],
            "range_end_utc": daily_candles[-1]["date_utc"],
            "cached_candidate_windows": len(h4_cache),
            "cache_updated": cache_updated,
            "base": bt_base,
            "doubled_cost": bt_double_cost,
            "delayed_fill": bt_delayed,
        },
    }

    next_state = {
        "pack_number": pack_number,
        "last_updated_utc": payload["generated_at_utc"],
        "last_updated_myt": payload["generated_at_myt"],
        "consecutive_btc_losses": int(prev_state.get("consecutive_btc_losses", 0)),
        "active_rotation": prev_state.get("active_rotation"),
        "journal": prev_state.get("journal", []),
    }

    _save_json(LATEST_PATH, payload)
    _save_json(STATE_PATH, next_state)

    print(
        f"[update] Pack #{pack_number} | Status: {p22_1['status']} | "
        f"Crash Warning: {p22_2['flush_timer']['state']} | "
        f"Daily candles: {len(daily_candles)} | ATH records: {p22_2['total_record_days']} | "
        f"Health: {data_health['status']}"
    )
    print(
        f"[backtest base] candidates={bt_base['candidate_breakout_days']} "
        f"retests={bt_base['valid_retests']} trades={bt_base['trades_executed']} "
        f"wins={bt_base['wins']} losses={bt_base['losses']} "
        f"end_btc={bt_base['end_btc']:.6f} ({bt_base['net_btc_pct']:+.2f}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
