"""Valuation "football field": implied value per share by method.

Each row is a range ``[low, high]`` with a ``mid`` marker, all in the same
currency and share basis as the quoted price, so they can sit on one axis with
the current price drawn as a vertical line.

Methods (each skipped, with a reason, when its inputs are missing):

* **Two-stage DCF** - bear / base / bull scenarios on TTM free cash flow using
  :func:`app.analysis.valuation.simple_dcf`.  Base growth is the company's own
  5-year revenue CAGR clamped to 0-15%; bear and bull shift growth and discount
  rate.  Stage two runs at half the stage-one rate.
* **Multiples vs own history** - the company's historical P/E, P/FCF and
  EV/EBIT (fiscal-year-end, up to 10 years), 25th-75th percentile with the
  median as marker, applied to TTM earnings / FCF / EBIT.
* **52-week range** - where the market itself has priced it in the last year.

A reverse DCF (the 10-year FCF growth the current price implies) is attached
as context rather than a bar, since it's a growth rate, not a price.

Everything is a heuristic to frame a question ("what do I have to believe?"),
not a price target.
"""
from __future__ import annotations

from typing import Any, Iterable

from .valuation import reverse_dcf, simple_dcf

HISTORY_YEARS = 10
MIN_HISTORY_POINTS = 3

# Scenario knobs. Kept as data so the UI can show exactly what was assumed.
DISCOUNT_RATE = {"bear": 0.11, "base": 0.10, "bull": 0.09}
TERMINAL_GROWTH = {"bear": 0.02, "base": 0.025, "bull": 0.03}
GROWTH_SHIFT = {"bear": -0.05, "base": 0.0, "bull": 0.04}
BASE_GROWTH_FLOOR, BASE_GROWTH_CAP = 0.0, 0.15
GROWTH_FLOOR, GROWTH_CAP = -0.05, 0.25


def _num(x: Any) -> float | None:
    try:
        if x is None:
            return None
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def percentile(values: Iterable[float], q: float) -> float | None:
    """Linear-interpolated percentile (same convention as numpy's default)."""
    xs = sorted(values)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def _latest_rows_by_fy(annual: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """One row per fiscal year (the latest period end wins)."""
    out: dict[int, dict[str, Any]] = {}
    for r in annual:
        fy = r.get("fy")
        if fy is None:
            continue
        fy = int(fy)
        if fy not in out or str(r.get("end") or "") > str(out[fy].get("end") or ""):
            out[fy] = r
    return out


def _trend_points(quality: dict[str, Any], key: str) -> list[tuple[int, float]]:
    vals = ((quality or {}).get(key) or {}).get("values") or []
    pts: dict[int, float] = {}
    for p in vals:
        fy, v = p.get("fy"), _num(p.get("value"))
        if fy is not None and v is not None:
            pts[int(fy)] = v  # last value per FY wins (dedupes legacy rows)
    return sorted(pts.items())[-HISTORY_YEARS:]


def historical_ev_ebit(
    annual: list[dict[str, Any]], pe_points: list[tuple[int, float]]
) -> list[tuple[int, float]]:
    """Fiscal-year-end EV/EBIT, reconstructed from the P/E history.

    ``pe_trend`` is computed as (FY-end price x diluted shares) / net income,
    so market cap at FY end = P/E x net income for that year - an exact
    inversion that avoids storing FY-end prices separately.
    EV = market cap + debt - cash - short-term investments.
    """
    rows = _latest_rows_by_fy(annual)
    out: list[tuple[int, float]] = []
    for fy, pe in pe_points:
        r = rows.get(fy)
        if not r:
            continue
        ni, ebit = _num(r.get("net_income")), _num(r.get("operating_income"))
        if ni is None or ni <= 0 or ebit is None or ebit <= 0 or pe <= 0:
            continue
        mcap = pe * ni
        debt = _num(r.get("total_debt"))
        if debt is None:
            parts = [_num(r.get("short_term_debt")), _num(r.get("long_term_debt"))]
            debt = sum(p for p in parts if p is not None)
        cash = (_num(r.get("cash")) or 0.0) + (_num(r.get("short_term_investments")) or 0.0)
        ev = mcap + debt - cash
        if ev > 0:
            out.append((fy, ev / ebit))
    return out


def _multiple_row(
    *,
    rid: str,
    label: str,
    name: str,
    history: list[tuple[int, float]],
    to_price,  # callable: multiple -> implied price per share
    basis: str,
    current_multiple: float | None,
) -> dict[str, Any]:
    clean = [(fy, m) for fy, m in history if m > 0]
    if len(clean) < MIN_HISTORY_POINTS:
        return _skip(rid, label, "multiples", f"Need {MIN_HISTORY_POINTS}+ years of positive historical {name}.")
    ms = [m for _, m in clean]
    p25, p50, p75 = percentile(ms, 0.25), percentile(ms, 0.5), percentile(ms, 0.75)
    low, mid, high = to_price(p25), to_price(p50), to_price(p75)
    if low is None or high is None or mid is None or high <= 0:
        return _skip(rid, label, "multiples", f"TTM {basis} is missing or negative.")
    return {
        "id": rid,
        "label": label,
        "group": "multiples",
        "available": True,
        "low": max(low, 0.0),
        "mid": max(mid, 0.0),
        "high": high,
        "detail": (
            f"{len(clean)}y history FY{clean[0][0]}-FY{clean[-1][0]}: "
            f"p25 {p25:.1f}x / median {p50:.1f}x / p75 {p75:.1f}x on TTM {basis}"
        ),
        "assumptions": {
            "p25": p25, "median": p50, "p75": p75,
            "current": current_multiple, "years": [fy for fy, _ in clean],
        },
    }


def _skip(rid: str, label: str, group: str, reason: str) -> dict[str, Any]:
    return {"id": rid, "label": label, "group": group, "available": False, "reason": reason}


def base_growth(growth: dict[str, Any]) -> tuple[float, str]:
    """Base-case stage-one growth from the company's own revenue history."""
    for key, name in (("revenue_5y", "5y revenue CAGR"), ("revenue_3y", "3y revenue CAGR")):
        g = _num(growth.get(key))
        if g is not None:
            return _clamp(g, BASE_GROWTH_FLOOR, BASE_GROWTH_CAP), name
    return 0.05, "default 5% (no revenue history)"


def dcf_scenarios(
    *, fcf: float | None, shares: float | None, net_cash: float | None, g_base: float
) -> dict[str, dict[str, Any]] | None:
    if fcf is None or fcf <= 0 or not shares or shares <= 0:
        return None
    out: dict[str, dict[str, Any]] = {}
    for case in ("bear", "base", "bull"):
        g1 = _clamp(g_base + GROWTH_SHIFT[case], GROWTH_FLOOR, GROWTH_CAP)
        res = simple_dcf(
            fcf_ttm=fcf,
            shares_outstanding=shares,
            net_cash=net_cash,
            growth_1_5=g1,
            growth_6_10=g1 / 2,
            terminal_growth=TERMINAL_GROWTH[case],
            discount_rate=DISCOUNT_RATE[case],
        )
        if res is None:
            return None
        out[case] = {
            "per_share": res["intrinsic_per_share"],
            "growth_1_5": g1,
            "growth_6_10": g1 / 2,
            "discount_rate": DISCOUNT_RATE[case],
            "terminal_growth": TERMINAL_GROWTH[case],
            "terminal_share_of_value": (
                res["terminal_pv"] / res["enterprise_pv"] if res["enterprise_pv"] else None
            ),
        }
    return out


def football_field(payload: dict[str, Any]) -> dict[str, Any]:
    m = payload.get("metrics") or {}
    v = m.get("valuation") or {}
    ttm = m.get("ttm") or {}
    growth = m.get("growth") or {}
    quality = payload.get("quality") or {}
    quote = payload.get("quote") or {}
    annual = [r for r in (m.get("annual") or []) if isinstance(r, dict)]

    price = _num(quote.get("price")) or _num(v.get("price"))
    shares = _num(v.get("shares_outstanding"))
    mcap = _num(v.get("market_cap"))
    if shares is None and mcap and price:
        shares = mcap / price
    net_cash = _num(v.get("net_cash"))
    fcf = _num(ttm.get("fcf"))
    ni = _num(ttm.get("net_income"))
    ebit = _num(ttm.get("operating_income"))

    def per_share(x: float | None) -> float | None:
        return x / shares if x is not None and shares else None

    rows: list[dict[str, Any]] = []

    # --- DCF -------------------------------------------------------------
    g_base, g_source = base_growth(growth)
    scen = dcf_scenarios(fcf=fcf, shares=shares, net_cash=net_cash, g_base=g_base)
    if scen:
        vals = [scen[c]["per_share"] for c in ("bear", "base", "bull")]
        rows.append({
            "id": "dcf",
            "label": "DCF (bear / base / bull)",
            "group": "dcf",
            "available": True,
            "low": max(min(vals), 0.0),
            "mid": scen["base"]["per_share"],
            "high": max(vals),
            "detail": (
                f"TTM FCF, base growth {g_base * 100:.1f}% ({g_source}) for 5y then half; "
                f"discount {DISCOUNT_RATE['bear'] * 100:.0f}/{DISCOUNT_RATE['base'] * 100:.0f}/"
                f"{DISCOUNT_RATE['bull'] * 100:.0f}%"
            ),
            "assumptions": {"scenarios": scen, "fcf_ttm": fcf, "net_cash": net_cash,
                            "base_growth_source": g_source},
        })
    else:
        rows.append(_skip("dcf", "DCF (bear / base / bull)", "dcf",
                          "Needs positive TTM free cash flow and a share count."))

    # --- Multiples vs own history ---------------------------------------
    pe_hist = _trend_points(quality, "pe_trend")
    eps = per_share(ni)
    rows.append(_multiple_row(
        rid="pe", label="P/E vs own history", name="P/E", history=pe_hist,
        to_price=lambda mult: mult * eps if eps is not None and eps > 0 else None,
        basis="EPS", current_multiple=_num(v.get("pe_ttm")),
    ))
    fcfps = per_share(fcf)
    rows.append(_multiple_row(
        rid="p_fcf", label="P/FCF vs own history", name="P/FCF", history=_trend_points(quality, "p_fcf_trend"),
        to_price=lambda mult: mult * fcfps if fcfps is not None and fcfps > 0 else None,
        basis="FCF", current_multiple=_num(v.get("p_fcf")),
    ))
    ev_ebit_hist = historical_ev_ebit(annual, pe_hist)

    def ev_to_price(mult: float) -> float | None:
        if ebit is None or ebit <= 0 or not shares:
            return None
        return (mult * ebit + (net_cash or 0.0)) / shares

    rows.append(_multiple_row(
        rid="ev_ebit", label="EV/EBIT vs own history", name="EV/EBIT", history=ev_ebit_hist,
        to_price=ev_to_price, basis="EBIT", current_multiple=_num(v.get("ev_ebit")),
    ))

    # --- Market ------------------------------------------------------------
    lo52, hi52 = _num(quote.get("fifty_two_week_low")), _num(quote.get("fifty_two_week_high"))
    if lo52 is not None and hi52 is not None and hi52 >= lo52 > 0:
        rows.append({
            "id": "range_52w", "label": "52-week trading range", "group": "market",
            "available": True, "low": lo52, "mid": None, "high": hi52,
            "detail": "Where the market has priced it over the last year.",
        })
    else:
        rows.append(_skip("range_52w", "52-week trading range", "market", "No 52-week range."))

    for r in rows:
        if r.get("available") and price and r.get("mid") is not None:
            r["mid_vs_price"] = r["mid"] / price - 1

    # --- Reverse DCF context --------------------------------------------
    rev = reverse_dcf(price=price, fcf_ttm=fcf, shares_outstanding=shares, net_cash=net_cash)
    reverse = None
    if rev:
        reverse = {
            "implied_growth": rev.get("implied_growth"),
            "note": rev.get("note"),
            "discount_rate": 0.10,
            "terminal_growth": 0.025,
            "fcf_cagr_5y": _num(growth.get("fcf_5y")),
            "revenue_cagr_5y": _num(growth.get("revenue_5y")),
        }

    available = [r for r in rows if r.get("available")]
    return {
        "price": price,
        "currency": (payload.get("company") or {}).get("quote_currency") or None,
        "rows": rows,
        "reverse_dcf": reverse,
        "axis": {
            "min": min([r["low"] for r in available] + ([price] if price else []), default=None),
            "max": max([r["high"] for r in available] + ([price] if price else []), default=None),
        },
        "method_note": (
            "Implied value per share on the traded share basis. Heuristic ranges, not price targets."
        ),
    }


def valuation_view(payload: dict[str, Any], dq: dict[str, Any] | None = None) -> dict[str, Any]:
    """Football field plus a guard: suppressed when data quality failed."""
    ff = football_field(payload)
    blockers = [c for c in (dq or {}).get("checks", []) if c.get("status") == "fail"]
    ff["blocked"] = bool(blockers)
    ff["blocked_reasons"] = [f"{c['label']}: {c['detail']}" for c in blockers]
    return ff
