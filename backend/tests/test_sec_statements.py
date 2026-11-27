import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sources.sec_statements import _classify_short_name


class StatementClassificationTests(unittest.TestCase):
    def test_financial_condition_title_is_balance_sheet(self) -> None:
        self.assertEqual(
            _classify_short_name(
                "Condensed Consolidated Statements of Financial Condition"
            ),
            "balance_sheet",
        )

    def test_financial_condition_parenthetical_is_skipped(self) -> None:
        self.assertIsNone(
            _classify_short_name(
                "Condensed Consolidated Statements of Financial Condition (Parenthetical)"
            )
        )


if __name__ == "__main__":
    unittest.main()
