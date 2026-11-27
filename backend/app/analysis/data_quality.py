"""Sanity checks on a tear-sheet payload.

Every number on the sheet is derived from SEC XBRL facts (or Yahoo for
non-SEC listings).  XBRL is messy: tags change between years, foreign filers
report in their home currency, comparative columns get re-tagged, and some
filers simply omit a concept.  These checks don't fix any of that - they make
it visible, so a ratio is never trusted blindly.

Each check returns ``{"id", "label", "status", "detail"}`` where status is one
of ``ok`` / ``warn`` / ``fail`` / ``unknown``.  The overall status is the worst
individual status (``unknown`` counts as ``ok`` for the roll-up).

``fail`` means "valuation multiples on this sheet are probably wrong" and the
football-field chart is suppressed.  ``warn`` means "read the 10-K before
relying on this".

All functions are pure (payload dict in, dict out) and cheap, so they run on
every request - including against older cached sheets.
"""
from __future__ import annotations

from datetime import date
from typing import Any

OK, WARN, FAIL, UNKNOWN = "ok", "warn", "fail", "unknown"
_RANK = {OK: 0, UNKNOWN: 0, WARN: 1, FAIL: 2}

# Tolerances (documented here so the UI text and tests agree).
BALANCE_WARN = 0.02   # |A - (L + E)| / A above 2% -> warn
BALANCE_FAIL = 0.10   # ... above 10% -> fail
FRESH_OK_DAYS = 150   # one quarter + 10-Q filing lag (~45d) + slack
FRESH_WARN_DAYS = 400  # beyond ~13 months the "latest" balance sheet is stale
SHARES_WARN = 0.15    # price-basis shares vs SEC diluted shares
TTM_LOW, TTM_HIGH = 0.6, 1.8  # TTM revenue / last-FY revenue plausible band
SHEET_AGE_WARN_DAYS = 7


def _num(x: Any) -> float | None:
    try:
        if x is None:
            return None
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if f == f else None  # drop NaN


def _parse_date(s: Any) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _check(cid: str, label: str, status: str, detail: str) -> dict[str, Any]:
    return {"id": cid, "label": label, "status": status, "detail": detail}


def _annual_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = (payload.get("metrics") or {}).get("annual") or []
    return [r for r in rows if isinstance(r, dict) and r.get("fy") is not None]


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


def check_balance_identity(payload: dict[str, Any]) -> dict[str, Any]:
    """Assets should equal liabilities + equity on the latest balance sheet.

    A gap usually means a tag was missed (e.g. equity excludes minority
    interest, or total liabilities isn't reported and was derived) or values
    from different filings/units got mixed.
    """
    label = "Assets = Liabilities + Equity"
    bs = (payload.get("metrics") or {}).get("balance_sheet") or {}
    a = _num(bs.get("total_assets"))
    li = _num(bs.get("total_liabilities"))
    e = _num(bs.get("total_equity"))
    if a is None or li is None or e is None or a <= 0:
        missing = [n for n, v in (("assets", a), ("liabilities", li), ("equity", e)) if v is None]
        return _check("balance_identity", label, UNKNOWN,
                      f"Can't verify - missing {', '.join(missing) or 'positive assets'}.")
    gap = abs(a - (li + e)) / a
    pct = f"{gap * 100:.1f}%"
    if gap > BALANCE_FAIL:
        return _check("balance_identity", label, FAIL,
                      f"Off by {pct} of assets - balance-sheet tags are inconsistent.")
    if gap > BALANCE_WARN:
        return _check("balance_identity", label, WARN,
                      f"Off by {pct} of assets (often minority interest or a missed tag).")
    return _check("balance_identity", label, OK, f"Ties within {pct}.")


def check_history_coverage(payload: dict[str, Any], *, window: int = 10) -> dict[str, Any]:
    """Look for missing fiscal years inside the recent history window."""
    label = "Annual history"
    years = sorted({int(r["fy"]) for r in _annual_rows(payload)})
    if not years:
        return _check("history_coverage", label, FAIL, "No annual statements found.")
    last = years[-1]
    recent = [y for y in years if y > last - window]
    first = recent[0]
    gaps = [y for y in range(first, last + 1) if y not in set(recent)]
    if gaps:
        return _check("history_coverage", label, WARN,
                      f"Missing FY {', '.join(map(str, gaps))} between FY{first}-FY{last}.")
    if len(recent) < 5:
        return _check("history_coverage", label, WARN,
                      f"Only {len(recent)} fiscal years - CAGRs and historical ranges are thin.")
    return _check("history_coverage", label, OK, f"{len(recent)} consecutive years (FY{first}-FY{last}).")


def check_annual_periodicity(payload: dict[str, Any]) -> dict[str, Any]:
    """Annual rows should be ~1 year apart with one row per fiscal year.

    Catches quarterly periods leaking into the annual table (an old extractor
    bug that inflated TTM figures ~2x).
    """
    label = "Annual periods"
    rows = _annual_rows(payload)
    fys = [int(r["fy"]) for r in rows]
    dupes = sorted({y for y in fys if fys.count(y) > 1})
    ends = sorted(d for d in (_parse_date(r.get("end")) for r in rows) if d)
    short = sum(1 for a, b in zip(ends, ends[1:]) if (b - a).days < 300)
    if dupes or short:
        bits = []
        if dupes:
            bits.append(f"duplicate FY {', '.join(map(str, dupes[-5:]))}")
        if short:
            bits.append(f"{short} period(s) <300 days apart")
        return _check("annual_periodicity", label, FAIL,
                      "Non-annual periods in the annual table: " + "; ".join(bits) + ".")
    if not rows:
        return _check("annual_periodicity", label, UNKNOWN, "No annual rows.")
    return _check("annual_periodicity", label, OK, "One period per fiscal year.")


def check_filing_freshness(payload: dict[str, Any], *, today: date | None = None) -> dict[str, Any]:
    """How old is the latest balance sheet the numbers are based on?"""
    label = "Latest filing"
    today = today or date.today()
    bs = (payload.get("metrics") or {}).get("balance_sheet") or {}
    as_of = _parse_date(bs.get("as_of"))
    if as_of is None:
        ends = [d for d in (_parse_date(r.get("end")) for r in _annual_rows(payload)) if d]
        as_of = max(ends) if ends else None
    if as_of is None:
        return _check("filing_freshness", label, UNKNOWN, "No period-end date available.")
    age = (today - as_of).days
    if age > FRESH_WARN_DAYS:
        return _check("filing_freshness", label, FAIL,
                      f"Latest period ends {as_of.isoformat()} ({age} days ago) - stale or delisted?")
    if age > FRESH_OK_DAYS:
        return _check("filing_freshness", label, WARN,
                      f"Latest period ends {as_of.isoformat()} ({age} days ago) - a newer filing may be missing.")
    return _check("filing_freshness", label, OK, f"Period ending {as_of.isoformat()} ({age} days ago).")


def check_share_count(payload: dict[str, Any]) -> dict[str, Any]:
    """Market cap / price share basis vs. the diluted shares in the filing.

    The sheet computes per-share values on the *traded* share basis
    (market cap / price).  If that disagrees with the filing's diluted share
    count, it is usually an ADR ratio, a second share class, or a recent
    buyback/issuance - per-share numbers then need a second look.
    """
    label = "Shares: market vs filing"
    m = payload.get("metrics") or {}
    v = m.get("valuation") or {}
    ttm = m.get("ttm") or {}
    traded = _num(v.get("shares_outstanding"))
    mcap, price = _num(v.get("market_cap")), _num(v.get("price"))
    if traded is None and mcap and price:
        traded = mcap / price
    # Latest fiscal-year diluted shares first: sheets cached before the TTM
    # share fix carry a TTM count that is 4x too high (quarters were summed).
    filed = None
    rows = _annual_rows(payload)
    if rows:
        filed = _num(max(rows, key=lambda r: (int(r["fy"]), str(r.get("end") or ""))).get("shares_diluted"))
    if filed is None:
        filed = _num(ttm.get("shares_diluted"))
    if not traded or not filed or traded <= 0 or filed <= 0:
        return _check("share_count", label, UNKNOWN, "Share counts unavailable.")
    diff = traded / filed - 1
    if abs(diff) > SHARES_WARN:
        return _check("share_count", label, WARN,
                      f"Market-implied shares differ from filed diluted shares by {diff * 100:+.0f}% "
                      "(ADR ratio, dual class, or stale count).")
    return _check("share_count", label, OK, f"Agree within {abs(diff) * 100:.1f}%.")


def check_currency(payload: dict[str, Any]) -> dict[str, Any]:
    """Statements and price must be in the same currency for any multiple."""
    label = "Currency"
    co = payload.get("company") or {}
    rep = (co.get("reporting_currency") or "").upper() or None
    quote = (co.get("quote_currency") or "").upper() or None
    if payload.get("data_source") == "sec_edgar" and quote is None:
        quote = "USD"
    if rep and quote:
        if rep != quote:
            return _check("currency", label, FAIL,
                          f"Statements in {rep}, price in {quote} - P/E, P/FCF and DCF per-share "
                          "values are not comparable (no FX conversion yet).")
        return _check("currency", label, OK, f"Statements and price both in {rep}.")
    if payload.get("data_source") == "yfinance_intl":
        return _check("currency", label, WARN,
                      "Non-SEC listing with unknown statement currency - OTC/foreign names often "
                      "report in local currency while the price is in USD.")
    return _check("currency", label, UNKNOWN, "Reporting currency not recorded on this cached sheet.")


def check_ttm_consistency(payload: dict[str, Any]) -> dict[str, Any]:
    """TTM revenue should be in the neighbourhood of the last fiscal year."""
    label = "TTM vs last fiscal year"
    m = payload.get("metrics") or {}
    ttm_rev = _num((m.get("ttm") or {}).get("revenue"))
    rows = _annual_rows(payload)
    fy_rev = None
    if rows:
        last = max(rows, key=lambda r: (int(r["fy"]), str(r.get("end") or "")))
        fy_rev = _num(last.get("revenue"))
    if ttm_rev is None or fy_rev is None or fy_rev <= 0:
        return _check("ttm_consistency", label, UNKNOWN, "TTM or annual revenue missing.")
    ratio = ttm_rev / fy_rev
    if ratio < TTM_LOW or ratio > TTM_HIGH:
        return _check("ttm_consistency", label, FAIL,
                      f"TTM revenue is {ratio:.2f}x the last fiscal year - quarters were probably "
                      "mis-summed or mixed with annual values.")
    return _check("ttm_consistency", label, OK, f"TTM revenue is {ratio:.2f}x last FY.")


def check_internal_consistency(payload: dict[str, Any]) -> dict[str, Any]:
    """Line items that must nest: gross profit >= operating income, NI <= revenue."""
    label = "Income statement nesting"
    ttm = (payload.get("metrics") or {}).get("ttm") or {}
    rev, gp = _num(ttm.get("revenue")), _num(ttm.get("gross_profit"))
    oi, ni = _num(ttm.get("operating_income")), _num(ttm.get("net_income"))
    problems = []
    if gp is not None and oi is not None and oi > 0 and gp < oi * 0.999:
        problems.append("operating income exceeds gross profit")
    if rev is not None and gp is not None and rev > 0 and gp > rev * 1.001:
        problems.append("gross profit exceeds revenue")
    if rev is not None and ni is not None and rev > 0 and ni > rev * 1.001:
        problems.append("net income exceeds revenue")
    if problems:
        return _check("internal_consistency", label, FAIL,
                      "TTM " + "; ".join(problems) + " - XBRL tags were mapped inconsistently.")
    if rev is None and gp is None and oi is None:
        return _check("internal_consistency", label, UNKNOWN, "No TTM income statement.")
    return _check("internal_consistency", label, OK, "Revenue >= gross profit >= operating income.")


def check_core_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """The handful of inputs every valuation needs."""
    label = "Core inputs present"
    m = payload.get("metrics") or {}
    ttm = m.get("ttm") or {}
    v = m.get("valuation") or {}
    fields = {
        "price": (payload.get("quote") or {}).get("price"),
        "market cap": v.get("market_cap"),
        "TTM revenue": ttm.get("revenue"),
        "TTM net income": ttm.get("net_income"),
        "TTM free cash flow": ttm.get("fcf"),
        "TTM operating income": ttm.get("operating_income"),
    }
    missing = [k for k, val in fields.items() if _num(val) is None]
    if "price" in missing or "market cap" in missing:
        return _check("core_fields", label, FAIL, "Missing " + ", ".join(missing) + ".")
    if missing:
        return _check("core_fields", label, WARN, "Missing " + ", ".join(missing) + ".")
    return _check("core_fields", label, OK, "Price, market cap and TTM revenue/EBIT/NI/FCF all present.")


def check_price_range(payload: dict[str, Any]) -> dict[str, Any]:
    """The quoted price should sit inside (roughly) its own 52-week range.

    If it doesn't, the price and the range came from different sources,
    listings or currencies (seen on ADRs where one feed quotes the home line).
    """
    label = "Price vs 52-week range"
    q = payload.get("quote") or {}
    price, lo, hi = _num(q.get("price")), _num(q.get("fifty_two_week_low")), _num(q.get("fifty_two_week_high"))
    if price is None or lo is None or hi is None or lo <= 0 or hi < lo:
        return _check("price_range", label, UNKNOWN, "Price or 52-week range missing.")
    if price < lo * 0.8 or price > hi * 1.2:
        return _check("price_range", label, WARN,
                      f"Price {price:,.2f} is outside the 52-week range {lo:,.2f}-{hi:,.2f} - "
                      "quote and range likely come from different feeds or currencies.")
    return _check("price_range", label, OK, f"{price:,.2f} within {lo:,.2f}-{hi:,.2f}.")


def check_sheet_age(payload: dict[str, Any], *, today: date | None = None) -> dict[str, Any]:
    """How long ago this sheet (incl. its embedded quote) was built."""
    label = "Sheet built"
    today = today or date.today()
    built = _parse_date(payload.get("updated_at"))
    if built is None:
        return _check("sheet_age", label, UNKNOWN, "Build date unknown.")
    age = (today - built).days
    if age > SHEET_AGE_WARN_DAYS:
        return _check("sheet_age", label, WARN,
                      f"Built {built.isoformat()} ({age} days ago) - price-based ratios may be stale.")
    return _check("sheet_age", label, OK, f"Built {built.isoformat()}.")


# ---------------------------------------------------------------------------
# Roll-up
# ---------------------------------------------------------------------------


def data_quality_report(payload: dict[str, Any], *, today: date | None = None) -> dict[str, Any]:
    checks = [
        check_currency(payload),
        check_balance_identity(payload),
        check_internal_consistency(payload),
        check_ttm_consistency(payload),
        check_annual_periodicity(payload),
        check_history_coverage(payload),
        check_share_count(payload),
        check_filing_freshness(payload, today=today),
        check_core_fields(payload),
        check_price_range(payload),
        check_sheet_age(payload, today=today),
    ]
    worst = max(checks, key=lambda c: _RANK[c["status"]])["status"]
    status = OK if worst == UNKNOWN else worst
    counts = {s: sum(1 for c in checks if c["status"] == s) for s in (OK, WARN, FAIL, UNKNOWN)}
    summary = {
        OK: "All sanity checks pass.",
        WARN: f"{counts[WARN]} warning(s) - check the flagged numbers against the filing.",
        FAIL: f"{counts[FAIL]} failed check(s) - don't trust valuation multiples on this sheet.",
    }[status]
    return {"status": status, "summary": summary, "counts": counts, "checks": checks}
