"""Zero-dependency Binance Spot BTCUSDT public kline fetcher."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Dict, List, Optional

BASE_URLS = (
    "https://data-api.binance.vision",
    "https://api.binance.com",
    "https://api1.binance.com",
)

SYMBOL = "BTCUSDT"
LISTING_START_MS = 1502928000000  # 2017-08-17T00:00:00Z
INTERVAL_MS = {
    "1d": 86_400_000,
    "4h": 14_400_000,
}


def parse_kline_row(row: list) -> Dict[str, object]:
    """Convert a raw Binance Spot kline array into a typed dictionary."""
    open_time_ms = int(row[0])
    close_time_ms = int(row[6])
    open_p = float(row[1])
    high_p = float(row[2])
    low_p = float(row[3])
    close_p = float(row[4])
    volume = float(row[5])
    quote_volume = float(row[7])
    trades = int(row[8])
    taker_buy_vol = float(row[9])
    taker_buy_quote_vol = float(row[10])
    taker_buy_share = (taker_buy_vol / volume) if volume > 0 else None

    dt_open = datetime.fromtimestamp(open_time_ms / 1000.0, tz=timezone.utc)
    return {
        "open_time_ms": open_time_ms,
        "close_time_ms": close_time_ms,
        "date_utc": dt_open.strftime("%Y-%m-%d"),
        "open_time_utc": dt_open.strftime("%Y-%m-%d %H:%M UTC"),
        "open": open_p,
        "high": high_p,
        "low": low_p,
        "close": close_p,
        "volume": volume,
        "quote_volume": quote_volume,
        "trades": trades,
        "taker_buy_vol": taker_buy_vol,
        "taker_buy_quote_vol": taker_buy_quote_vol,
        "taker_buy_share": taker_buy_share,
    }


def _http_get_json(url: str, timeout: int = 20, retries: int = 3) -> tuple[object, str]:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "shannon-daemon-method/1.0 (read-only public market data)",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8")), url
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 404, 451):
                raise
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Failed GET {url}: {last_err}")


def fetch_klines_batch(
    interval: str,
    start_time_ms: Optional[int] = None,
    end_time_ms: Optional[int] = None,
    limit: int = 1000,
    symbol: str = SYMBOL,
) -> tuple[List[list], str]:
    """Fetch a single klines page, trying fallback Binance public mirrors."""
    params: Dict[str, object] = {
        "symbol": symbol,
        "interval": interval,
        "limit": limit,
    }
    if start_time_ms is not None:
        params["startTime"] = int(start_time_ms)
    if end_time_ms is not None:
        params["endTime"] = int(end_time_ms)

    query = urllib.parse.urlencode(params)
    errors: List[str] = []
    for base in BASE_URLS:
        url = f"{base}/api/v3/klines?{query}"
        try:
            data, _ = _http_get_json(url)
            if not isinstance(data, list):
                raise ValueError(f"Unexpected payload type: {type(data)}")
            return data, base
        except Exception as exc:
            errors.append(f"{base}: {exc}")
    raise RuntimeError(f"All Binance endpoints failed for {interval}: " + " | ".join(errors))


def fetch_klines_range(
    interval: str,
    start_time_ms: int,
    end_time_ms: Optional[int] = None,
    now_ms: Optional[int] = None,
    completed_only: bool = True,
    symbol: str = SYMBOL,
    sleep_sec: float = 0.08,
) -> tuple[List[Dict[str, object]], List[str]]:
    """Paginate forward across a time range and return sorted, deduplicated candles."""
    if now_ms is None:
        now_ms = int(time.time() * 1000)

    by_open: Dict[int, Dict[str, object]] = {}
    sources_used: List[str] = []
    cursor = int(start_time_ms)
    step_ms = INTERVAL_MS[interval]

    while True:
        if end_time_ms is not None and cursor > end_time_ms:
            break
        raw_rows, base_used = fetch_klines_batch(
            interval=interval,
            start_time_ms=cursor,
            end_time_ms=end_time_ms,
            limit=1000,
            symbol=symbol,
        )
        if base_used not in sources_used:
            sources_used.append(base_used)
        if not raw_rows:
            break

        for row in raw_rows:
            candle = parse_kline_row(row)
            if completed_only and int(candle["close_time_ms"]) >= now_ms:
                continue
            by_open[int(candle["open_time_ms"])] = candle

        last_open = int(raw_rows[-1][0])
        if last_open < cursor:
            break
        next_cursor = last_open + step_ms
        if len(raw_rows) < 1000:
            break
        if end_time_ms is not None and next_cursor > end_time_ms:
            break
        if completed_only and next_cursor >= now_ms:
            break
        cursor = next_cursor
        if sleep_sec > 0:
            time.sleep(sleep_sec)

    candles = [by_open[k] for k in sorted(by_open.keys())]
    return candles, sources_used


def fetch_full_daily_history(now_ms: Optional[int] = None) -> tuple[List[Dict[str, object]], List[str]]:
    """Fetch all completed Binance Spot BTCUSDT daily UTC candles since listing."""
    return fetch_klines_range(
        interval="1d",
        start_time_ms=LISTING_START_MS,
        now_ms=now_ms,
        completed_only=True,
    )


def fetch_recent_h4(bars: int = 200, now_ms: Optional[int] = None) -> tuple[List[Dict[str, object]], List[str]]:
    """Fetch the latest completed 4-hour candles."""
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    start_ms = now_ms - (bars + 4) * INTERVAL_MS["4h"]
    candles, sources = fetch_klines_range(
        interval="4h",
        start_time_ms=start_ms,
        now_ms=now_ms,
        completed_only=True,
    )
    return candles[-bars:], sources


def check_candle_continuity(candles: List[Dict[str, object]], interval: str, now_ms: int) -> Dict[str, object]:
    """Validate candle freshness, contiguity, and non-zero volume."""
    issues: List[str] = []
    step_ms = INTERVAL_MS[interval]
    if not candles:
        return {
            "ok": False,
            "count": 0,
            "gaps": [],
            "zero_volume_recent": 0,
            "stale_hours": None,
            "issues": [f"No {interval} candles returned"],
        }

    gaps: List[str] = []
    for prev, curr in zip(candles, candles[1:]):
        diff = int(curr["open_time_ms"]) - int(prev["open_time_ms"])
        if diff != step_ms:
            gaps.append(f"{prev['open_time_utc']} -> {curr['open_time_utc']} (diff {diff // 3_600_000}h)")

    recent_slice = candles[-12:] if interval == "4h" else candles[-25:]
    zero_vol_recent = sum(1 for c in recent_slice if float(c["volume"]) <= 0 or c["taker_buy_share"] is None)

    last_close_ms = int(candles[-1]["close_time_ms"])
    stale_ms = max(0, now_ms - last_close_ms)
    stale_hours = round(stale_ms / 3_600_000.0, 2)
    max_stale_hours = 30.0 if interval == "1d" else 8.0

    if gaps:
        issues.append(f"{len(gaps)} gap(s) in {interval} candles")
    if zero_vol_recent > 0:
        issues.append(f"{zero_vol_recent} zero/missing-volume candle(s) in recent {interval} window")
    if stale_hours > max_stale_hours:
        issues.append(f"{interval} data is stale ({stale_hours:.1f}h since last completed candle close)")

    return {
        "ok": len(issues) == 0,
        "count": len(candles),
        "latest_open_utc": candles[-1]["open_time_utc"],
        "latest_date_utc": candles[-1]["date_utc"],
        "gaps_count": len(gaps),
        "gaps": gaps[:5],
        "zero_volume_recent": zero_vol_recent,
        "stale_hours": stale_hours,
        "issues": issues,
    }
