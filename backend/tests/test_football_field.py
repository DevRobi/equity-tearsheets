import math

import pytest

from app.analysis import football_field as ff
from app.analysis.valuation import reverse_dcf, simple_dcf


def test_percentile_matches_numpy_linear():
    xs = [10, 20, 30, 40]
    assert ff.percentile(xs, 0.5) == 25
    assert ff.percentile(xs, 0.25) == pytest.approx(17.5)
    assert ff.percentile(xs, 0.75) == pytest.approx(32.5)
    assert ff.percentile([7], 0.9) == 7
    assert ff.percentile([], 0.5) is None


def test_simple_dcf_hand_computed():
    # Zero growth, r=10%, g_terminal=0, 10 years: value = FCF / r (perpetuity).
    res = simple_dcf(
        fcf_ttm=100.0, shares_outstanding=10.0, net_cash=50.0,
        growth_1_5=0.0, growth_6_10=0.0, terminal_growth=0.0, discount_rate=0.10,
    )
    assert res["enterprise_pv"] == pytest.approx(1000.0)
    assert res["intrinsic_per_share"] == pytest.approx(105.0)  # (1000 + 50) / 10


def test_reverse_dcf_round_trip():
    g = 0.07
    # Build the price a constant-growth DCF implies, then solve back for g.
    pv, fcf = 0.0, 100.0
    for y in range(1, 11):
        fcf *= 1 + g
        pv += fcf / 1.10 ** y
    pv += fcf * 1.025 / (0.10 - 0.025) / 1.10 ** 10
    price = pv / 10.0
    res = reverse_dcf(price=price, fcf_ttm=100.0, shares_outstanding=10.0, net_cash=0.0)
    assert res["implied_growth"] == pytest.approx(g, abs=1e-6)


def test_dcf_scenarios_are_ordered():
    sc = ff.dcf_scenarios(fcf=100.0, shares=10.0, net_cash=0.0, g_base=0.08)
    assert sc["bear"]["per_share"] < sc["base"]["per_share"] < sc["bull"]["per_share"]
    assert sc["base"]["growth_1_5"] == pytest.approx(0.08)
    assert sc["base"]["growth_6_10"] == pytest.approx(0.04)
    assert sc["bear"]["growth_1_5"] == pytest.approx(0.03)
    assert ff.dcf_scenarios(fcf=-5.0, shares=10.0, net_cash=0.0, g_base=0.08) is None


def test_base_growth_clamped():
    assert ff.base_growth({"revenue_5y": 0.40})[0] == ff.BASE_GROWTH_CAP
    assert ff.base_growth({"revenue_5y": -0.10})[0] == 0.0
    assert ff.base_growth({"revenue_5y": None, "revenue_3y": 0.06})[0] == pytest.approx(0.06)
    assert ff.base_growth({})[0] == 0.05


def test_historical_ev_ebit_inverts_pe():
    annual = [
        {"fy": 2024, "end": "2024-12-31", "net_income": 50.0, "operating_income": 80.0,
         "short_term_debt": 10.0, "long_term_debt": 90.0, "cash": 30.0, "short_term_investments": 20.0},
    ]
    # P/E 20 -> market cap 1000; EV = 1000 + 100 - 50 = 1050; EV/EBIT = 13.125
    out = ff.historical_ev_ebit(annual, [(2024, 20.0)])
    assert out == [(2024, pytest.approx(13.125))]
    # Negative earnings years are skipped.
    annual[0]["net_income"] = -1.0
    assert ff.historical_ev_ebit(annual, [(2024, 20.0)]) == []


def _payload():
    years = range(2017, 2026)
    return {
        "company": {"quote_currency": "USD"},
        "quote": {"price": 50.0, "fifty_two_week_low": 40.0, "fifty_two_week_high": 60.0},
        "metrics": {
            "valuation": {"price": 50.0, "market_cap": 500.0, "shares_outstanding": 10.0,
                          "net_cash": 20.0, "pe_ttm": 12.5, "p_fcf": 10.0, "ev_ebit": 8.0},
            "ttm": {"fcf": 50.0, "net_income": 40.0, "operating_income": 60.0},
            "growth": {"revenue_5y": 0.06, "fcf_5y": 0.05},
            "annual": [
                {"fy": y, "end": f"{y}-12-31", "net_income": 40.0, "operating_income": 60.0,
                 "total_debt": 0.0, "cash": 20.0}
                for y in years
            ],
        },
        "quality": {
            "pe_trend": {"values": [{"fy": y, "value": v} for y, v in zip(years, [10, 12, 14, 16, 18, 20, 22, 24, 26])]},
            "p_fcf_trend": {"values": [{"fy": 2024, "value": 15.0}]},  # too short
        },
    }


def test_football_field_rows():
    out = ff.football_field(_payload())
    rows = {r["id"]: r for r in out["rows"]}
    assert out["price"] == 50.0

    # P/E: history median 18x, p25 14x, p75 22x on EPS 4.0.
    pe = rows["pe"]
    assert pe["available"]
    assert pe["mid"] == pytest.approx(72.0)
    assert pe["low"] == pytest.approx(56.0)
    assert pe["high"] == pytest.approx(88.0)
    assert pe["mid_vs_price"] == pytest.approx(72.0 / 50.0 - 1)

    # P/FCF has only one year of history -> skipped with a reason.
    assert rows["p_fcf"]["available"] is False and "historical P/FCF" in rows["p_fcf"]["reason"]

    # EV/EBIT: mcap = pe*40, EV = mcap - 20, /60; implied = (m*60 + 20)/10.
    evs = sorted((pe_v * 40 - 20) / 60 for pe_v in [10, 12, 14, 16, 18, 20, 22, 24, 26])
    med = ff.percentile(evs, 0.5)
    assert rows["ev_ebit"]["mid"] == pytest.approx((med * 60 + 20) / 10)

    dcf = rows["dcf"]
    assert dcf["low"] <= dcf["mid"] <= dcf["high"]
    assert rows["range_52w"]["low"] == 40.0 and rows["range_52w"]["high"] == 60.0

    rev = out["reverse_dcf"]
    assert rev and -0.2 < rev["implied_growth"] < 0.6
    assert out["axis"]["min"] <= 40.0 and out["axis"]["max"] >= dcf["high"]


def test_negative_fcf_skips_dcf_but_keeps_multiples():
    p = _payload()
    p["metrics"]["ttm"]["fcf"] = -10.0
    rows = {r["id"]: r for r in ff.football_field(p)["rows"]}
    assert rows["dcf"]["available"] is False
    assert rows["pe"]["available"] is True


def test_valuation_view_blocked_by_failed_check():
    dq = {"checks": [{"label": "Currency", "status": "fail", "detail": "TWD vs USD"},
                     {"label": "Shares", "status": "warn", "detail": "x"}]}
    out = ff.valuation_view(_payload(), dq)
    assert out["blocked"] is True
    assert out["blocked_reasons"] == ["Currency: TWD vs USD"]
    assert ff.valuation_view(_payload(), {"checks": []})["blocked"] is False


def test_no_nan_leaks():
    p = _payload()
    p["metrics"]["ttm"]["net_income"] = float("nan")
    rows = {r["id"]: r for r in ff.football_field(p)["rows"]}
    assert rows["pe"]["available"] is False
    for r in rows.values():
        for k in ("low", "mid", "high"):
            if r.get(k) is not None:
                assert not math.isnan(r[k])
