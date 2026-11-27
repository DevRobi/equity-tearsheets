from datetime import date

from app.analysis import data_quality as dq


def _payload(**over):
    p = {
        "data_source": "sec_edgar",
        "updated_at": "2026-11-20",
        "company": {"reporting_currency": "USD", "quote_currency": "USD"},
        "quote": {"price": 100.0},
        "metrics": {
            "valuation": {"price": 100.0, "market_cap": 1_000.0, "shares_outstanding": 10.0},
            "ttm": {
                "revenue": 500.0, "gross_profit": 200.0, "operating_income": 100.0,
                "net_income": 80.0, "fcf": 90.0, "shares_diluted": 10.2,
            },
            "balance_sheet": {
                "as_of": "2026-09-30", "total_assets": 1000.0,
                "total_liabilities": 600.0, "total_equity": 400.0,
            },
            "annual": [
                {"fy": y, "end": f"{y}-12-31", "revenue": 400.0 + y - 2016, "shares_diluted": 10.2}
                for y in range(2016, 2026)
            ],
        },
    }
    for k, v in over.items():
        p[k] = v
    return p


TODAY = date(2026, 11, 24)


def test_clean_payload_is_ok():
    rep = dq.data_quality_report(_payload(), today=TODAY)
    assert rep["status"] == "ok", rep
    assert rep["counts"]["fail"] == 0 and rep["counts"]["warn"] == 0


def test_balance_identity_thresholds():
    p = _payload()
    p["metrics"]["balance_sheet"]["total_equity"] = 370.0  # 3% gap
    assert dq.check_balance_identity(p)["status"] == "warn"
    p["metrics"]["balance_sheet"]["total_equity"] = 250.0  # 15% gap
    assert dq.check_balance_identity(p)["status"] == "fail"
    p["metrics"]["balance_sheet"]["total_equity"] = None
    assert dq.check_balance_identity(p)["status"] == "unknown"


def test_missing_years_flagged():
    p = _payload()
    p["metrics"]["annual"] = [r for r in p["metrics"]["annual"] if r["fy"] not in (2019, 2021)]
    c = dq.check_history_coverage(p)
    assert c["status"] == "warn"
    assert "2019" in c["detail"] and "2021" in c["detail"]


def test_short_history_warns():
    p = _payload()
    p["metrics"]["annual"] = p["metrics"]["annual"][-3:]
    assert dq.check_history_coverage(p)["status"] == "warn"


def test_quarterly_rows_in_annual_table_fail():
    p = _payload()
    p["metrics"]["annual"].append({"fy": 2025, "end": "2025-03-31", "revenue": 120.0})
    assert dq.check_annual_periodicity(p)["status"] == "fail"


def test_filing_freshness():
    p = _payload()
    assert dq.check_filing_freshness(p, today=TODAY)["status"] == "ok"
    p["metrics"]["balance_sheet"]["as_of"] = "2026-03-31"  # 238 days
    assert dq.check_filing_freshness(p, today=TODAY)["status"] == "warn"
    p["metrics"]["balance_sheet"]["as_of"] = "2025-06-30"
    assert dq.check_filing_freshness(p, today=TODAY)["status"] == "fail"


def test_share_count_mismatch_warns():
    p = _payload()
    for r in p["metrics"]["annual"]:
        r["shares_diluted"] = 50.0  # e.g. ADR ratio 5:1
    c = dq.check_share_count(p)
    assert c["status"] == "warn" and "-80%" in c["detail"]


def test_currency_mismatch_fails():
    p = _payload(company={"reporting_currency": "TWD", "quote_currency": "USD"})
    c = dq.check_currency(p)
    assert c["status"] == "fail" and "TWD" in c["detail"]
    rep = dq.data_quality_report(p, today=TODAY)
    assert rep["status"] == "fail"


def test_currency_unknown_for_intl_listing_warns():
    p = _payload(company={}, data_source="yfinance_intl")
    assert dq.check_currency(p)["status"] == "warn"


def test_currency_sec_defaults_quote_to_usd():
    p = _payload(company={"reporting_currency": "USD"})
    assert dq.check_currency(p)["status"] == "ok"


def test_ttm_double_counting_fails():
    p = _payload()
    p["metrics"]["ttm"]["revenue"] = 2.1 * p["metrics"]["annual"][-1]["revenue"]
    assert dq.check_ttm_consistency(p)["status"] == "fail"


def test_income_statement_nesting():
    p = _payload()
    p["metrics"]["ttm"]["gross_profit"] = 50.0  # < operating income 100
    assert dq.check_internal_consistency(p)["status"] == "fail"


def test_missing_core_fields():
    p = _payload()
    p["metrics"]["ttm"]["fcf"] = None
    assert dq.check_core_fields(p)["status"] == "warn"
    p["quote"]["price"] = None
    assert dq.check_core_fields(p)["status"] == "fail"


def test_nan_is_treated_as_missing():
    p = _payload()
    p["metrics"]["balance_sheet"]["total_assets"] = float("nan")
    assert dq.check_balance_identity(p)["status"] == "unknown"


def test_price_outside_52w_range_warns():
    p = _payload()
    p["quote"].update({"fifty_two_week_low": 80.0, "fifty_two_week_high": 120.0})
    assert dq.check_price_range(p)["status"] == "ok"
    p["quote"].update({"fifty_two_week_low": 1375.0, "fifty_two_week_high": 2590.0})
    assert dq.check_price_range(p)["status"] == "warn"


def test_share_check_prefers_annual_over_inflated_ttm():
    p = _payload()
    p["metrics"]["ttm"]["shares_diluted"] = 40.8  # legacy 4x-summed TTM value
    assert dq.check_share_count(p)["status"] == "ok"
