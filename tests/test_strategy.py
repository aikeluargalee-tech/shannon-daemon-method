"""Unit tests for Shannon Daemon Method (P22.1 v1.0 & P22.2 ATH/Crash)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from ath_crash import analyze_ath_and_crash
from strategy_v1 import (
    DAY_MS,
    H4_MS,
    check_buyback_exit,
    evaluate_retest_window,
    evaluate_worked_example_sizing,
    simulate_buyback_outcome,
)


def _bar(open_ms: int, o: float, h: float, l: float, c: float, vol: float = 100.0, tbs: float = 0.5) -> dict:
    return {
        "open_time_ms": open_ms,
        "close_time_ms": open_ms + H4_MS - 1,
        "open_time_utc": f"t+{open_ms}",
        "open": o,
        "high": h,
        "low": l,
        "close": c,
        "volume": vol,
        "taker_buy_share": tbs,
    }


class TestStrategyWorkedExample(unittest.TestCase):
    def test_exact_spec_worked_example(self) -> None:
        sizing = evaluate_worked_example_sizing(
            btc=1.0,
            usdt=46000.0,
            A=162000.0,
            M=145000.0,
            R=165000.0,
            S=160000.0,
            fee=0.0015,
            apply_step_rounding=True,
        )
        self.assertTrue(sizing["valid"])
        self.assertAlmostEqual(sizing["B"], 159520.36, places=2)
        self.assertAlmostEqual(sizing["rr_ratio"], 2.6499, places=3)
        self.assertAlmostEqual(sizing["E"], 206000.0, places=2)
        self.assertAlmostEqual(sizing["qty_btc"], 0.06250, places=5)
        self.assertAlmostEqual(sizing["btc_remaining"], 0.93750, places=5)
        self.assertAlmostEqual(sizing["net_proceeds_usdt"], 9985.00, places=2)
        self.assertAlmostEqual(sizing["planned_gain_usdt"], 907.52, places=2)
        self.assertAlmostEqual(sizing["planned_risk_usdt"], 342.48, places=2)
        self.assertEqual(sizing["binding_cap"], "10,000 USDT cap")

        # Three worked outcomes from the spec
        bounce = simulate_buyback_outcome(1.0, 0.06250, 9985.0, 147000.0, fee=0.0015)
        self.assertAlmostEqual(bounce["final_btc"], 1.00532328, places=7)
        self.assertAlmostEqual(bounce["value_diff_usdt"], 782.52, places=1)

        rally = simulate_buyback_outcome(1.0, 0.06250, 9985.0, 166000.0, fee=0.0015)
        self.assertAlmostEqual(rally["final_btc"], 0.99756038, places=7)
        self.assertAlmostEqual(rally["value_diff_usdt"], -404.98, places=1)

        flat = simulate_buyback_outcome(1.0, 0.06250, 9985.0, 160000.0, fee=0.0015)
        self.assertAlmostEqual(flat["final_btc"], 0.99981264, places=7)
        self.assertAlmostEqual(flat["value_diff_usdt"], -29.98, places=1)


class TestRetestAndCancellation(unittest.TestCase):
    def test_valid_retest_on_first_bar(self) -> None:
        bars = [_bar(0, 160500, 162500, 159400, 160000, vol=500.0, tbs=0.46)]
        res = evaluate_retest_window(bars, A=162000.0, M=145000.0, breakout_high=165000.0)
        self.assertEqual(res["state"], "VALID_RETEST")
        self.assertEqual(res["R"], 165000.0)

    def test_cancellation_priority_close_above_A(self) -> None:
        bars = [_bar(0, 160500, 163000, 159400, 162000, vol=500.0, tbs=0.40)]
        res = evaluate_retest_window(bars, A=162000.0, M=145000.0, breakout_high=165000.0)
        self.assertEqual(res["state"], "CANCELLED")
        self.assertEqual(res["bars_checked"][0]["outcome"], "CANCEL_RECLAIM")

    def test_cancellation_priority_touches_M_on_retest_candle(self) -> None:
        # Even though high >= A, close < A, and taker-buy < 50%, touching M cancels!
        bars = [_bar(0, 160500, 162500, 145000, 160000, vol=500.0, tbs=0.42)]
        res = evaluate_retest_window(bars, A=162000.0, M=145000.0, breakout_high=165000.0)
        self.assertEqual(res["state"], "CANCELLED")
        self.assertEqual(res["bars_checked"][0]["outcome"], "CANCEL_MEAN")

    def test_expiry_after_6_bars(self) -> None:
        bars = [_bar(i * H4_MS, 160000, 161000, 159000, 160200, vol=500.0, tbs=0.45) for i in range(6)]
        res = evaluate_retest_window(bars, A=162000.0, M=145000.0, breakout_high=165000.0)
        self.assertEqual(res["state"], "CANCELLED")


class TestBuybackExits(unittest.TestCase):
    def test_priority_1_beats_priority_2_and_3(self) -> None:
        sale_ms = 0
        # Bar 0 touches M; Bar 125 is both day 21 AND closes >= R AND bounces > prev high
        bars = [_bar(0, 150000, 151000, 144500, 146000, vol=100, tbs=0.40)]
        bars.append(_bar(21 * DAY_MS - H4_MS, 147000, 166000, 147000, 165000, vol=200, tbs=0.60))
        res = check_buyback_exit(bars, sale_time_ms=sale_ms, R=165000.0, M=145000.0)
        self.assertTrue(res["triggered"])
        self.assertEqual(res["priority"], 1)
        self.assertEqual(res["reason"], "RALLY_RESUMES")

    def test_touch_M_alone_does_not_trigger(self) -> None:
        bars = [_bar(0, 149000, 150000, 144000, 146600, vol=100, tbs=0.60)]
        res = check_buyback_exit(bars, sale_time_ms=0, R=165000.0, M=145000.0)
        self.assertFalse(res["triggered"])
        self.assertTrue(res["touched_m"])

    def test_confirmed_bounce_on_later_bar(self) -> None:
        bars = [
            _bar(0, 149000, 146600, 144500, 145500, vol=100, tbs=0.44),
            _bar(H4_MS, 145500, 147500, 145200, 147000, vol=150, tbs=0.54),
        ]
        res = check_buyback_exit(bars, sale_time_ms=0, R=165000.0, M=145000.0)
        self.assertTrue(res["triggered"])
        self.assertEqual(res["priority"], 3)
        self.assertEqual(res["reason"], "CONFIRMED_BOUNCE")

    def test_priority_2_beats_priority_3_at_21d(self) -> None:
        bars = [
            _bar(0, 149000, 146600, 144500, 145500, vol=100, tbs=0.44),
            _bar(21 * DAY_MS - H4_MS, 145500, 147500, 145200, 147000, vol=150, tbs=0.54),
        ]
        res = check_buyback_exit(bars, sale_time_ms=0, R=165000.0, M=145000.0)
        self.assertTrue(res["triggered"])
        self.assertEqual(res["priority"], 2)
        self.assertEqual(res["reason"], "TIME_EXPIRY_21D")


class TestP22_2HistoricalAudit(unittest.TestCase):
    def test_reproduces_106_records_if_fixture_exists(self) -> None:
        # Optional cross-check against P23.2 frozen spot.json if present locally in scratch
        fixture = (
            Path(__file__).resolve().parent.parent.parent.parent
            / "brain"
            / "2a9d4694-6da3-42c4-8c1f-97a729f0b774"
            / "scratch"
            / "extracted_p23_2"
            / "1.2.2 ATH-Crash-Verification-2026-12-24"
            / "inputs"
            / "spot.json"
        )
        if not fixture.exists():
            self.skipTest("Optional local P23.2 spot.json fixture not present")

        raw = json.loads(fixture.read_text(encoding="utf-8"))
        # Handle list-of-lists or dict format cleanly
        rows = raw["rows"] if isinstance(raw, dict) and "rows" in raw else raw
        candles = [
            {
                "date_utc": r[0],
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "close_time_ms": 0,
            }
            for r in rows
        ]
        res = analyze_ath_and_crash(candles, cutoff_date_utc="2026-10-09")
        self.assertEqual(res["total_record_days"], 106)
        self.assertEqual(
            res["records_by_year"],
            {"2017": 40, "2020": 11, "2021": 23, "2024": 20, "2025": 12},
        )
        self.assertEqual(res["base_rates"]["first_10pct_close_d3_8"]["record"]["hits"], 27)
        self.assertEqual(res["base_rates"]["both_timing_tests"]["record"]["hits"], 18)
        self.assertEqual(res["base_rates"]["return_below_prior_ath"]["eventually_all"]["hits"], 106)


if __name__ == "__main__":
    unittest.main()
