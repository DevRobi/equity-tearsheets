import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.metrics.ratios import compute_all
from app.sources.sec import Fact, NormalizedFacts


def fact(value, end, fy, fp="FY"):
    return Fact(value=value, end=end, fy=fy, fp=fp, form="10-K", filed=end)


class RatioCalculationTests(unittest.TestCase):
    def test_returns_use_average_balance_sheet_denominators(self):
        annual = {
            "equity": [fact(100.0, "2024-12-31", 2024)],
            "assets": [fact(300.0, "2024-12-31", 2024)],
            "liabilities_current": [fact(80.0, "2024-12-31", 2024)],
        }
        quarterly = {
            "net_income": [
                fact(10.0, "2025-03-31", 2025, "Q1"),
                fact(10.0, "2025-06-30", 2025, "Q2"),
                fact(10.0, "2025-09-30", 2025, "Q3"),
                fact(10.0, "2025-12-31", 2025, "Q4"),
            ],
            "operating_income": [
                fact(12.0, "2025-03-31", 2025, "Q1"),
                fact(12.0, "2025-06-30", 2025, "Q2"),
                fact(12.0, "2025-09-30", 2025, "Q3"),
                fact(12.0, "2025-12-31", 2025, "Q4"),
            ],
            "equity": [fact(140.0, "2025-12-31", 2025, "Q4")],
            "assets": [fact(340.0, "2025-12-31", 2025, "Q4")],
            "liabilities_current": [fact(100.0, "2025-12-31", 2025, "Q4")],
        }
        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly=quarterly, point_in_time={}),
            price=10.0,
            shares_outstanding=10.0,
        )

        self.assertAlmostEqual(metrics["returns"]["roe"], 40.0 / 120.0)
        self.assertAlmostEqual(metrics["returns"]["roa"], 40.0 / 320.0)
        self.assertAlmostEqual(metrics["returns"]["roce"], 48.0 / 120.0)

    def test_newer_annual_fact_wins_over_stale_quarterly_series(self):
        annual = {
            "net_income": [fact(50.0, "2025-12-31", 2025)],
            "equity": [fact(100.0, "2025-12-31", 2025)],
        }
        quarterly = {
            "net_income": [
                fact(-5.0, "2024-03-31", 2024, "Q1"),
                fact(-5.0, "2024-06-30", 2024, "Q2"),
                fact(-5.0, "2024-09-30", 2024, "Q3"),
                fact(-5.0, "2024-12-31", 2024, "Q4"),
            ],
        }
        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly=quarterly, point_in_time={}),
            price=10.0,
            shares_outstanding=10.0,
        )

        self.assertEqual(metrics["valuation"]["pe_ttm"], 2.0)
        self.assertEqual(metrics["returns"]["roe"], 0.5)

    def test_nonconsecutive_quarters_do_not_form_ttm(self):
        annual = {
            "net_income": [fact(50.0, "2025-12-31", 2025)],
            "equity": [fact(100.0, "2025-12-31", 2025)],
        }
        quarterly = {
            "net_income": [
                fact(-5.0, "2021-06-30", 2021, "Q2"),
                fact(-5.0, "2023-06-30", 2023, "Q2"),
                fact(-5.0, "2025-06-30", 2025, "Q2"),
                fact(-5.0, "2026-06-30", 2026, "Q2"),
            ],
        }
        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly=quarterly, point_in_time={}),
            price=10.0,
            shares_outstanding=10.0,
        )

        self.assertEqual(metrics["valuation"]["pe_ttm"], 2.0)

    def test_market_cap_override_drives_positive_valuation_ratios(self):
        annual = {
            "net_income": [fact(20.0, "2025-12-31", 2025)],
            "cfo": [fact(30.0, "2025-12-31", 2025)],
            "capex": [fact(10.0, "2025-12-31", 2025)],
            "equity": [fact(50.0, "2025-12-31", 2025)],
        }
        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly={}, point_in_time={}),
            price=10.0,
            shares_outstanding=100.0,
            market_cap_override=200.0,
        )
        self.assertEqual(metrics["valuation"]["market_cap"], 200.0)
        self.assertEqual(metrics["valuation"]["pe_ttm"], 10.0)
        self.assertEqual(metrics["valuation"]["p_fcf"], 10.0)

        annual["cfo"] = [fact(5.0, "2025-12-31", 2025)]
        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly={}, point_in_time={}),
            price=10.0,
            shares_outstanding=100.0,
            market_cap_override=200.0,
        )
        self.assertIsNone(metrics["valuation"]["p_fcf"])

    def test_trailing_cash_dividends_drive_current_yield(self):
        annual = {
            "dps": [fact(1.0, "2025-12-31", 2025)],
            "eps_diluted": [fact(4.0, "2025-12-31", 2025)],
        }

        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly={}, point_in_time={}),
            price=20.0,
            shares_outstanding=10.0,
            ttm_dividend_dps=2.0,
        )

        self.assertEqual(metrics["valuation"]["dividend_yield"], 0.10)
        self.assertEqual(metrics["dividends"]["annual_dps"], 2.0)
        self.assertEqual(metrics["dividends"]["payout_ratio"], 0.50)
        self.assertEqual(metrics["dividends"]["yield_basis"], "ttm_cash_365d")

    def test_confirmed_zero_trailing_dividend_overrides_stale_fiscal_dps(self):
        annual = {
            "dps": [fact(1.0, "2025-12-31", 2025)],
            "eps_diluted": [fact(4.0, "2025-12-31", 2025)],
        }

        metrics = compute_all(
            NormalizedFacts(annual=annual, quarterly={}, point_in_time={}),
            price=20.0,
            shares_outstanding=10.0,
            ttm_dividend_dps=0.0,
        )

        self.assertEqual(metrics["valuation"]["dividend_yield"], 0.0)
        self.assertEqual(metrics["dividends"]["annual_dps"], 0.0)
        self.assertEqual(metrics["dividends"]["payout_ratio"], 0.0)
        self.assertEqual(metrics["dividends"]["yield_basis"], "ttm_cash_365d")


if __name__ == "__main__":
    unittest.main()


class TtmShareCountTests(unittest.TestCase):
    def test_ttm_diluted_shares_are_averaged_not_summed(self):
        # Regression: TTM shares used to be the *sum* of 4 quarters (4x too high).
        quarterly = {
            "shares_diluted": [
                fact(104.0, "2025-03-31", 2025, "Q1"),
                fact(102.0, "2025-06-30", 2025, "Q2"),
                fact(98.0, "2025-09-30", 2025, "Q3"),
                fact(96.0, "2025-12-31", 2025, "Q4"),
            ],
            "net_income": [
                fact(10.0, d, 2025, q)
                for d, q in (("2025-03-31", "Q1"), ("2025-06-30", "Q2"), ("2025-09-30", "Q3"), ("2025-12-31", "Q4"))
            ],
        }
        metrics = compute_all(
            NormalizedFacts(annual={}, quarterly=quarterly, point_in_time={}),
            price=10.0,
            shares_outstanding=100.0,
        )
        self.assertAlmostEqual(metrics["ttm"]["shares_diluted"], 100.0)
        self.assertAlmostEqual(metrics["ttm"]["net_income"], 40.0)
