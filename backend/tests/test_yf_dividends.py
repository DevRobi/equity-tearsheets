import math
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sources.yf import trailing_dividend_dps_from_series


class TrailingDividendTests(unittest.TestCase):
    def test_sums_split_adjusted_distributions_in_trailing_365_days(self):
        dividends = [
            (date(2025, 6, 15), 0.25),
            (date(2025, 6, 16), 0.25),
            (date(2025, 9, 15), 0.25),
            (date(2025, 12, 15), 1.25),
            (date(2026, 3, 15), 0.25),
            (date(2026, 6, 15), 0.25),
            (date(2026, 6, 16), 9.00),
        ]

        result = trailing_dividend_dps_from_series(
            dividends,
            as_of=date(2026, 6, 15),
        )

        self.assertEqual(result, 2.25)

    def test_empty_series_is_confirmed_zero_but_missing_series_is_unknown(self):
        self.assertEqual(
            trailing_dividend_dps_from_series([], as_of=date(2026, 6, 15)),
            0.0,
        )
        self.assertIsNone(
            trailing_dividend_dps_from_series(None, as_of=date(2026, 6, 15))
        )

    def test_ignores_invalid_and_non_cash_values(self):
        dividends = [
            (date(2026, 1, 1), -1.0),
            (date(2026, 2, 1), 0.0),
            (date(2026, 3, 1), math.nan),
            ("not-a-date", 5.0),
            (date(2026, 4, 1), 0.40),
        ]

        result = trailing_dividend_dps_from_series(
            dividends,
            as_of=date(2026, 6, 15),
        )

        self.assertEqual(result, 0.40)


if __name__ == "__main__":
    unittest.main()
