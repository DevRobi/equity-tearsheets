from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sources import sec_edgar_facts as adapter


class FakeItem:
    def __init__(self, concept: str, values: dict[str, float | None]) -> None:
        self.concept = concept
        self.values = values


class FakeStatement:
    def __init__(self, periods: list[str], items: list[FakeItem]) -> None:
        self.periods = periods
        self.items = items

    def __iter__(self):
        return iter(self.items)


class FakeFact:
    def __init__(
        self,
        *,
        numeric_value: float | None = None,
        period_end: date | None = None,
    ) -> None:
        self.numeric_value = numeric_value
        self.period_end = period_end


class FakeFacts:
    shares_outstanding = None
    shares_outstanding_fact = None

    def __init__(self) -> None:
        annual = ["FY 2025"]
        quarterly = ["Q1 2025", "Q2 2025", "Q3 2025", "Q4 2025"]
        self._income = {
            "annual": FakeStatement(
                annual,
                [
                    FakeItem("Revenues", {"FY 2025": 100.0}),
                    FakeItem("OperatingIncomeLoss", {"FY 2025": 50.0}),
                    FakeItem(
                        "SellingGeneralAndAdministrativeExpense",
                        {"FY 2025": 20.0},
                    ),
                    FakeItem(
                        "PolicyholderBenefitsAndClaimsIncurredNet",
                        {"FY 2025": 25.0},
                    ),
                ],
            ),
            "quarterly": FakeStatement(
                quarterly,
                [
                    FakeItem(
                        "Revenues",
                        {
                            "Q1 2025": 20.0,
                            "Q2 2025": 25.0,
                            "Q3 2025": 25.0,
                            "Q4 2025": None,
                        },
                    ),
                    FakeItem(
                        "OperatingIncomeLoss",
                        {
                            "Q1 2025": 8.0,
                            "Q2 2025": 12.0,
                            "Q3 2025": 14.0,
                            "Q4 2025": 16.0,
                        },
                    ),
                    FakeItem(
                        "SellingGeneralAndAdministrativeExpense",
                        {
                            "Q1 2025": 3.0,
                            "Q2 2025": 4.0,
                            "Q3 2025": 6.0,
                            "Q4 2025": 7.0,
                        },
                    ),
                    FakeItem(
                        "PolicyholderBenefitsAndClaimsIncurredNet",
                        {
                            "Q1 2025": 5.0,
                            "Q2 2025": 6.0,
                            "Q3 2025": 7.0,
                            "Q4 2025": 8.0,
                        },
                    ),
                ],
            ),
        }

    def income_statement(self, *, periods: int, period: str):
        return self._income[period]

    def balance_sheet(self, *, periods: int, period: str):
        return FakeStatement(self._income[period].periods, [])

    def cashflow_statement(self, *, periods: int, period: str):
        return FakeStatement(self._income[period].periods, [])

    def time_series(self, concept: str, periods: int):
        return None

    def get_concept(self, name: str, period: str):
        return None

    def get_fact(self, concept: str, period: str):
        ends = {
            "FY 2025": date(2025, 12, 31),
            "Q1 2025": date(2025, 3, 31),
            "Q2 2025": date(2025, 6, 30),
            "Q3 2025": date(2025, 9, 30),
        }
        if concept.endswith("NetIncomeLoss") and period in ends:
            return FakeFact(period_end=ends[period])
        return None


class FakeCompany:
    fiscal_year_end = "1231"

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker

    def get_facts(self):
        return FakeFacts()


class EdgarFactsAdapterTests(unittest.TestCase):
    def test_statement_rows_are_mapped_by_concept(self) -> None:
        statement = FakeStatement(
            ["FY 2025"],
            [
                FakeItem("Revenues", {"FY 2025": 100.0}),
                FakeItem(
                    "PolicyholderBenefitsAndClaimsIncurredNet",
                    {"FY 2025": 25.0},
                ),
            ],
        )

        values = adapter._statement_period_values(statement, adapter._INCOME_ROWS)

        self.assertEqual(values["FY 2025"]["revenue"], 100.0)
        self.assertEqual(values["FY 2025"]["_insurance_claims"], 25.0)

    def test_insurer_gross_profit_requires_claims_presentation(self) -> None:
        insurer = {
            "operating_income": 50.0,
            "sga": 20.0,
            "_insurance_claims": 25.0,
        }
        adapter._derive_insurer_gross_profit(insurer, impairment=2.0)
        self.assertEqual(insurer["gross_profit"], 72.0)

        ordinary = {"operating_income": 50.0, "sga": 20.0}
        adapter._derive_insurer_gross_profit(ordinary, impairment=2.0)
        self.assertNotIn("gross_profit", ordinary)

    def test_dataframe_table_preserves_edgartools_rows(self) -> None:
        dataframe = pd.DataFrame(
            [
                {
                    "concept": "Revenues",
                    "label": "Total Revenue",
                    "depth": 1,
                    "is_abstract": False,
                    "is_total": True,
                    "section": None,
                    "FY 2025": 100.0,
                    "FY 2024": 90.0,
                }
            ]
        ).set_index("concept")

        table = adapter._dataframe_table(
            dataframe,
            cadence="annual",
            title="Income Statement",
        )

        self.assertEqual(table["periods"], ["FY 2025", "FY 2024"])
        self.assertEqual(table["rows"][0]["concept"], "Revenues")
        self.assertEqual(table["rows"][0]["values"], [100.0, 90.0])
        self.assertTrue(table["rows"][0]["is_total"])

    def test_build_reconstructs_q4_and_derives_insurer_gross_profit(self) -> None:
        old_identity = adapter._identity_set
        adapter._identity_set = True
        try:
            with patch("edgar.Company", FakeCompany):
                normalized = adapter.build_normalized_facts("TEST")
        finally:
            adapter._identity_set = old_identity

        self.assertIsNotNone(normalized)
        annual_gp = normalized.annual["gross_profit"][-1]
        self.assertEqual(annual_gp.value, 70.0)

        q4_revenue = next(
            fact for fact in normalized.quarterly["revenue"] if fact.fp == "Q4"
        )
        self.assertEqual(q4_revenue.value, 30.0)
        self.assertEqual(q4_revenue.end, "2025-12-31")

        q4_gp = next(
            fact for fact in normalized.quarterly["gross_profit"] if fact.fp == "Q4"
        )
        self.assertEqual(q4_gp.value, 23.0)


if __name__ == "__main__":
    unittest.main()
