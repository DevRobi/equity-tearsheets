import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.metrics.cagr import (
    cagr_row_fields,
    derivable_row_fields,
    share_buyback_from_cagr,
    share_buyback_over,
)


class WindowedGrowthTests(unittest.TestCase):
    def test_share_buyback_over_is_positive_when_share_count_falls(self) -> None:
        shares = [100.0, 98.0, 95.0, 90.0, 85.0, 80.0]

        self.assertAlmostEqual(share_buyback_over(shares, 5), 0.2)

    def test_share_buyback_over_is_negative_for_dilution(self) -> None:
        self.assertAlmostEqual(share_buyback_over([100.0, 120.0], 1), -0.2)

    def test_share_buyback_from_cagr_is_negative_for_dilution(self) -> None:
        self.assertAlmostEqual(
            share_buyback_from_cagr((175.733 / 118.389) ** (1 / 5) - 1, 5),
            1 - 175.733 / 118.389,
        )

    def test_cagr_row_fields_adds_share_buyback_windows(self) -> None:
        annual = [
            {"shares_diluted": shares}
            for shares in [100.0, 98.0, 95.0, 90.0, 85.0, 80.0]
        ]

        fields = cagr_row_fields(annual)

        self.assertAlmostEqual(fields["share_buyback_1"], (85.0 - 80.0) / 85.0)
        self.assertAlmostEqual(fields["share_buyback_5"], 0.2)

    def test_derivable_fields_prefer_canonical_split_adjusted_share_growth(self) -> None:
        metrics = {
            "growth": {"shares_out_5y": (175.733 / 118.389) ** (1 / 5) - 1},
            "annual": [
                {"shares_diluted": value}
                for value in [473.556, 122.864, 154.495, 169.720, 168.818, 175.733]
            ],
        }

        fields = derivable_row_fields(metrics, None)

        self.assertLess(fields["share_buyback_5"], 0)
        self.assertAlmostEqual(
            fields["share_buyback_5"],
            1 - 175.733 / 118.389,
        )


if __name__ == "__main__":
    unittest.main()
