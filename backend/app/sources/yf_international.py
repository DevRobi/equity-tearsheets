"""Non-US tear sheets (Korea, Japan, Canada, EU) via Yahoo Finance only.

Tickers are recognized by exchange suffix (e.g. ``.KS``, ``.T``, ``.TO``, ``.AS``).
Fundamentals and market data both come from yfinance — separate from the
SEC EDGAR path used for US listings.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

import pandas as pd
import yfinance as yf

from ..analysis.quality_history import quality_from_annual_rows, valuation_trends_from_annual_rows
from ..metrics.cagr import derivable_row_fields
from . import yf as yf_soft

INTL_QUALITY_HISTORY_YEARS = 5

# Korea: KOSPI / KOSDAQ
_KR_SUFFIXES = frozenset({".KS", ".KQ"})
# Japan (Tokyo — Toronto uses ``.TO``, not ``.T``)
_JP_SUFFIX = ".T"
# Canada: TSX / TSX-V
_CA_SUFFIXES = frozenset({".TO", ".V"})
# Major European / Yahoo suffixes (London included)
_EU_SUFFIXES = frozenset({
    ".PA",
    ".DE",
    ".F",
    ".AS",
    ".BR",
    ".MI",
    ".MC",
    ".L",
    ".SW",
    ".VI",
    ".LS",
    ".HE",
    ".OL",
    ".ST",
    ".CO",
    ".IC",
    ".WA",
    ".BD",
    ".PR",
    ".AT",
    ".IR",
    ".LU",
})

# Additional single-exchange Yahoo markets (financialdata.net directory).
_HK_SUFFIX = ".HK"  # Hong Kong
_SG_SUFFIX = ".SI"  # Singapore
_IN_SUFFIXES = frozenset({".NS", ".BO"})  # India: NSE + Bombay/BSE
_BR_SUFFIX = ".SA"  # Brazil (São Paulo)
_MX_SUFFIX = ".MX"  # Mexico
_ID_SUFFIX = ".JK"  # Indonesia (Jakarta)
_MY_SUFFIX = ".KL"  # Malaysia (Kuala Lumpur)

IntlRegion = Literal[
    "kr", "jp", "ca", "eu", "hk", "sg", "in", "br", "mx", "id", "my", "otc"
]


def yf_intl_region(ticker: str) -> IntlRegion | None:
    """Return region bucket if *ticker* should use the Yahoo-only pipeline."""
    t = ticker.strip().upper()
    if any(t.endswith(s) for s in _KR_SUFFIXES):
        return "kr"
    if any(t.endswith(s) for s in _CA_SUFFIXES):
        return "ca"
    if t.endswith(_JP_SUFFIX):
        return "jp"
    if any(t.endswith(s) for s in _EU_SUFFIXES):
        return "eu"
    if t.endswith(_HK_SUFFIX):
        return "hk"
    if t.endswith(_SG_SUFFIX):
        return "sg"
    if any(t.endswith(s) for s in _IN_SUFFIXES):
        return "in"
    if t.endswith(_BR_SUFFIX):
        return "br"
    if t.endswith(_MX_SUFFIX):
        return "mx"
    if t.endswith(_ID_SUFFIX):
        return "id"
    if t.endswith(_MY_SUFFIX):
        return "my"
    return None


def search_yahoo_intl_candidates(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Use Yahoo Finance search; keep only tickers that map to our intl suffix set."""
    q = (query or "").strip()
    if len(q) < 2:
        return []
    try:
        s = yf.Search(q, max_results=min(50, max(12, limit * 5)), news_count=0)
        quotes = s.quotes or []
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in quotes:
        if row.get("quoteType") != "EQUITY":
            continue
        sym = row.get("symbol")
        if not sym or not isinstance(sym, str):
            continue
        u = sym.upper().strip()
        if yf_intl_region(u) is None:
            continue
        if u in seen:
            continue
        seen.add(u)
        name = row.get("longname") or row.get("shortname") or u
        exch = row.get("exchDisp") or row.get("exchange") or ""
        out.append({"ticker": u, "name": str(name), "exchange_hint": str(exch)})
        if len(out) >= limit:
            break
    return out


def _safe_float(x: Any) -> float | None:
    if x is None:
        return None
    try:
        if isinstance(x, (float, int)) and x == x:
            return float(x)
        v = float(x)
        if v != v:
            return None
        return v
    except (TypeError, ValueError):
        return None


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def _pick_row(df: pd.DataFrame | None, *candidates: str) -> pd.Series | None:
    if df is None or df.empty:
        return None
    for name in candidates:
        if name in df.index:
            return df.loc[name]
    return None


def _cell(series: pd.Series | None, col) -> float | None:
    if series is None:
        return None
    try:
        return _safe_float(series.get(col))
    except Exception:
        return None


def _sum_last_n_quarters(df: pd.DataFrame | None, *candidates: str, n: int = 4) -> float | None:
    row = _pick_row(df, *candidates)
    if row is None:
        return None
    cols = list(df.columns)[:n]
    if not cols:
        return None
    total = 0.0
    any_ = False
    for c in cols:
        v = _safe_float(row.get(c))
        if v is not None:
            total += v
            any_ = True
    return total if any_ else None


def _latest_quarter_col(df: pd.DataFrame | None):
    if df is None or df.empty:
        return None
    return df.columns[0]


def _cagr(first: float | None, last: float | None, years: int) -> float | None:
    if first is None or last is None or years <= 0:
        return None
    if first <= 0 or last <= 0:
        return None
    return (last / first) ** (1.0 / years) - 1.0


def _growth_from_annual_revenue(annual_income: pd.DataFrame | None) -> dict[str, float | None]:
    rev_row = _pick_row(annual_income, "Total Revenue", "Operating Revenue", "Revenue")
    out: dict[str, float | None] = {f"{k}_{n}y": None for k in (
        "revenue", "eps", "fcf", "dividend", "market_cap", "shares_out", "total_liabilities"
    ) for n in (1, 3, 5)}
    out["revenue_yoy"] = None
    out["fcf_positive_yoy_years"] = None
    if rev_row is None or annual_income is None or annual_income.empty:
        return out
    cols = sorted(annual_income.columns, key=lambda c: pd.Timestamp(c).to_pydatetime(), reverse=False)
    vals: list[tuple[Any, float]] = []
    for c in cols:
        v = _safe_float(rev_row.get(c))
        if v is not None and v > 0:
            vals.append((c, v))
    if len(vals) < 2:
        return out
    # horizons: 1y = last vs prior; 3y = last vs 3 back; 5y = last vs 5 back
    series = [v for _, v in vals]
    for label_years, span in (("1", 1), ("3", 3), ("5", 5)):
        if len(series) > span:
            out[f"revenue_{label_years}y"] = _cagr(series[-(span + 1)], series[-1], span)
    return out


def _statement_rows_annual(
    inc: pd.DataFrame | None,
    bs: pd.DataFrame | None,
    cf: pd.DataFrame | None,
) -> list[dict[str, Any]]:
    if inc is None or inc.empty:
        return []
    cols = sorted(inc.columns, key=lambda c: pd.Timestamp(c).to_pydatetime(), reverse=False)
    rev_r = _pick_row(inc, "Total Revenue", "Operating Revenue", "Revenue")
    cogs_r = _pick_row(inc, "Cost Of Revenue", "Cost of Revenue", "Reconciled Cost Of Revenue")
    gp_r = _pick_row(inc, "Gross Profit")
    op_r = _pick_row(inc, "Operating Income", "Total Operating Income As Reported")
    da_r = _pick_row(inc, "Reconciled Depreciation", "Depreciation And Amortization")
    ebitda_r = _pick_row(inc, "EBITDA", "Normalized EBITDA")
    ni_r = _pick_row(inc, "Net Income Common Stockholders", "Net Income")
    eps_r = _pick_row(inc, "Diluted EPS", "Basic EPS")
    sh_r = _pick_row(inc, "Diluted Average Shares", "Basic Average Shares")
    out: list[dict[str, Any]] = []
    for c in cols[-8:]:
        ts = pd.Timestamp(c)
        end = ts.strftime("%Y-%m-%d")
        fy = int(ts.year)
        cfo = _cell(_pick_row(cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), c)
        capex_v = _cell(_pick_row(cf, "Capital Expenditure"), c)
        fcf_v = None
        if cfo is not None and capex_v is not None:
            fcf_v = cfo + capex_v if capex_v < 0 else cfo - abs(capex_v)
        row = {
            "fy": fy,
            "end": end,
            "fp": None,
            "revenue": _cell(rev_r, c),
            "cost_of_revenue": _cell(cogs_r, c),
            "gross_profit": _cell(gp_r, c),
            "rnd": None,
            "sga": None,
            "operating_income": _cell(op_r, c),
            "da": _cell(da_r, c),
            "ebitda": _cell(ebitda_r, c),
            "net_income": _cell(ni_r, c),
            "eps_diluted": _cell(eps_r, c),
            "shares_diluted": _cell(sh_r, c),
            "assets": _cell(_pick_row(bs, "Total Assets"), c),
            "equity": _cell(_pick_row(bs, "Stockholders Equity", "Common Stock Equity"), c),
            "cash": _cell(_pick_row(bs, "Cash And Cash Equivalents"), c),
            "short_term_investments": _cell(
                _pick_row(bs, "Other Short Term Investments", "Short Term Investments"), c
            ),
            "receivables": _cell(
                _pick_row(bs, "Accounts Receivable", "Receivables", "Net Receivables"), c
            ),
            "inventory": _cell(_pick_row(bs, "Inventory"), c),
            "current_assets": _cell(_pick_row(bs, "Current Assets", "Total Current Assets"), c),
            "ppe": _cell(_pick_row(bs, "Net PPE", "Property Plant Equipment"), c),
            "goodwill": _cell(_pick_row(bs, "Goodwill"), c),
            "intangibles": _cell(
                _pick_row(bs, "Other Intangible Assets", "Intangible Assets"), c
            ),
            "accounts_payable": _cell(
                _pick_row(bs, "Payables", "Accounts Payable", "Payables And Accrued Expenses"), c
            ),
            "current_liabilities": _cell(
                _pick_row(bs, "Current Liabilities", "Total Current Liabilities"), c
            ),
            "short_term_debt": _cell(_pick_row(bs, "Current Debt"), c),
            "long_term_debt": _cell(_pick_row(bs, "Long Term Debt"), c),
            "total_debt": _cell(_pick_row(bs, "Total Debt"), c),
            "retained_earnings": _cell(_pick_row(bs, "Retained Earnings"), c),
            "cfo": cfo,
            "capex": capex_v,
            "fcf": fcf_v,
            "sbc": _cell(_pick_row(cf, "Stock Based Compensation"), c),
            "dividends_paid": _cell(_pick_row(cf, "Cash Dividends Paid", "Common Stock Dividend Paid"), c),
            "buybacks": _cell(_pick_row(cf, "Repurchase Of Capital Stock"), c),
            "total_liabilities": _cell(_pick_row(bs, "Total Liabilities Net Minority Interest", "Total Liabilities"), c),
        }
        out.append(row)
    return out


def build_intl_stock_payload(ticker: str, region: IntlRegion) -> dict[str, Any] | None:
    """Return the same top-level shape as :func:`routes.stock.get_stock` for SEC names."""
    sym = ticker.strip().upper()
    t = yf.Ticker(sym)

    info: dict[str, Any] = {}
    try:
        info = t.info or {}
    except Exception:
        info = {}

    fi: Any = None
    try:
        fi = t.fast_info
    except Exception:
        fi = None

    price = _safe_float(getattr(fi, "last_price", None) if fi is not None else None)
    if price is None:
        price = _safe_float(info.get("regularMarketPrice") or info.get("currentPrice"))
    if price is None:
        price = _safe_float(info.get("previousClose"))

    q_inc = t.quarterly_income_stmt
    q_bs = t.quarterly_balance_sheet
    q_cf = t.quarterly_cashflow
    a_inc = t.income_stmt
    a_bs = t.balance_sheet
    a_cf = t.cashflow

    ttm_rev = _sum_last_n_quarters(q_inc, "Total Revenue", "Operating Revenue", "Revenue")
    if ttm_rev is None and price is None:
        return None

    ttm_gp = _sum_last_n_quarters(q_inc, "Gross Profit")
    ttm_cogs = _sum_last_n_quarters(q_inc, "Cost Of Revenue", "Cost of Revenue", "Reconciled Cost Of Revenue")
    if ttm_gp is None and ttm_rev is not None and ttm_cogs is not None:
        ttm_gp = ttm_rev - ttm_cogs

    ttm_ebit = _sum_last_n_quarters(q_inc, "Operating Income", "Total Operating Income As Reported")
    ttm_da = _sum_last_n_quarters(q_inc, "Reconciled Depreciation", "Depreciation And Amortization")
    ttm_ebitda = None
    if ttm_ebit is not None and ttm_da is not None:
        ttm_ebitda = ttm_ebit + ttm_da
    ttm_ebitda = ttm_ebitda or _sum_last_n_quarters(q_inc, "EBITDA", "Normalized EBITDA")

    ttm_ni = _sum_last_n_quarters(q_inc, "Net Income Common Stockholders", "Net Income")
    ttm_cfo = _sum_last_n_quarters(q_cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
    ttm_capex = _sum_last_n_quarters(q_cf, "Capital Expenditure")
    ttm_fcf = _sum_last_n_quarters(q_cf, "Free Cash Flow")
    if ttm_fcf is None and ttm_cfo is not None and ttm_capex is not None:
        ttm_fcf = ttm_cfo + ttm_capex if ttm_capex < 0 else ttm_cfo - abs(ttm_capex)

    ttm_sbc = _sum_last_n_quarters(q_cf, "Stock Based Compensation")
    ttm_div_paid = _sum_last_n_quarters(q_cf, "Cash Dividends Paid", "Common Stock Dividend Paid")
    ttm_buybacks = _sum_last_n_quarters(q_cf, "Repurchase Of Capital Stock")

    # TTM EPS: sum last 4 diluted EPS quarters if available
    eps_row = _pick_row(q_inc, "Diluted EPS", "Basic EPS")
    ttm_eps = None
    if eps_row is not None and q_inc is not None and not q_inc.empty:
        cols = list(q_inc.columns)[:4]
        acc = 0.0
        n = 0
        for c in cols:
            v = _safe_float(eps_row.get(c))
            if v is not None:
                acc += v
                n += 1
        if n >= 4:
            ttm_eps = acc

    sh_row = _pick_row(q_inc, "Diluted Average Shares", "Basic Average Shares", "Ordinary Shares Number")
    ttm_shares_avg = None
    if sh_row is not None and q_inc is not None and not q_inc.empty:
        cols = list(q_inc.columns)[:4]
        vals = [_safe_float(sh_row.get(c)) for c in cols]
        nums = [v for v in vals if v is not None]
        if nums:
            ttm_shares_avg = sum(nums) / len(nums)

    shares_out = _safe_float(getattr(fi, "shares", None) if fi is not None else None)
    if shares_out is None:
        shares_out = _safe_float(info.get("sharesOutstanding"))
    if shares_out is None and ttm_shares_avg is not None:
        shares_out = ttm_shares_avg

    lc = _latest_quarter_col(q_bs)
    cash_st = _cell(_pick_row(q_bs, "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"), lc)
    std = _cell(_pick_row(q_bs, "Current Debt"), lc)
    ltd = _cell(_pick_row(q_bs, "Long Term Debt"), lc)
    total_debt = _cell(_pick_row(q_bs, "Total Debt"), lc)
    if total_debt is None and (std is not None or ltd is not None):
        total_debt = (std or 0.0) + (ltd or 0.0)

    cur_a = _cell(_pick_row(q_bs, "Current Assets"), lc)
    cur_l = _cell(_pick_row(q_bs, "Current Liabilities"), lc)
    tot_a = _cell(_pick_row(q_bs, "Total Assets"), lc)
    tot_l = _cell(_pick_row(q_bs, "Total Liabilities Net Minority Interest", "Total Liabilities"), lc)
    equity = _cell(_pick_row(q_bs, "Stockholders Equity", "Common Stock Equity"), lc)
    goodwill = _cell(_pick_row(q_bs, "Goodwill"), lc) or 0.0
    intang = _cell(_pick_row(q_bs, "Other Intangible Assets"), lc) or 0.0
    inv = _cell(_pick_row(q_bs, "Inventory"), lc) or 0.0

    net_cash = None
    if cash_st is not None and total_debt is not None:
        net_cash = cash_st - total_debt

    mcap = _safe_float(info.get("marketCap"))
    if mcap is None and price is not None and shares_out is not None:
        mcap = price * shares_out

    ev = _safe_float(info.get("enterpriseValue"))
    if ev is None and mcap is not None and total_debt is not None and cash_st is not None:
        ev = mcap + total_debt - cash_st
    if ev is None and mcap is not None and net_cash is not None:
        ev = mcap - net_cash

    # Balance-sheet-as-of label
    as_of = None
    if lc is not None:
        as_of = pd.Timestamp(lc).strftime("%Y-%m-%d")

    pe = _safe_div(mcap, ttm_ni) if ttm_ni and ttm_ni > 0 else _safe_float(info.get("trailingPE"))
    pb = _safe_div(mcap, equity) if equity and equity > 0 else _safe_float(info.get("priceToBook"))
    ps = _safe_div(mcap, ttm_rev) if ttm_rev and ttm_rev > 0 else _safe_float(info.get("priceToSalesTrailing12Months"))
    p_fcf = _safe_div(mcap, ttm_fcf) if ttm_fcf and ttm_fcf > 0 else None

    earn_y = _safe_div(ttm_ni, mcap)
    fcf_y = _safe_div(ttm_fcf, mcap)

    oe_y = None
    if ttm_cfo is not None and ttm_capex is not None and ttm_da is not None and mcap is not None and mcap > 0:
        maint = min(abs(ttm_capex), ttm_da)
        oe = ttm_cfo - maint
        oe_y = _safe_div(oe, mcap)
    elif ttm_fcf is not None and mcap is not None and mcap > 0:
        oe_y = fcf_y

    try:
        annual_dps = yf_soft.trailing_dividend_dps_from_series(t.dividends)
    except Exception:
        annual_dps = None
    div_y = _safe_div(annual_dps, price) if annual_dps is not None else None
    payout = (
        _safe_div(annual_dps * shares_out, ttm_ni)
        if annual_dps is not None and shares_out and ttm_ni
        else None
    )

    interest = _sum_last_n_quarters(q_inc, "Interest Expense", "Interest Expense Non Operating", "Net Interest Income")

    gross_m = _safe_div(ttm_gp, ttm_rev)
    ebit_m = _safe_div(ttm_ebit, ttm_rev)
    ebitda_m = _safe_div(ttm_ebitda, ttm_rev)
    net_m = _safe_div(ttm_ni, ttm_rev)
    fcf_m = _safe_div(ttm_fcf, ttm_rev)

    tax_rate = 0.21
    nopat = None
    if ttm_ebit is not None:
        nopat = ttm_ebit * (1 - tax_rate)
    invested = None
    if equity is not None and total_debt is not None:
        invested = equity + total_debt
    roic = _safe_div(nopat, invested) if invested and invested > 0 else None
    roce = None
    if ttm_ebit is not None and tot_a is not None and cur_l is not None:
        cap_employed = tot_a - cur_l
        roce = _safe_div(ttm_ebit, cap_employed) if cap_employed and cap_employed > 0 else None
    roe = _safe_div(ttm_ni, equity) if equity and equity > 0 else None
    roa = _safe_div(ttm_ni, tot_a) if tot_a and tot_a > 0 else None
    asset_turn = _safe_div(ttm_rev, tot_a) if tot_a and tot_a > 0 else None

    fcf_to_ni = _safe_div(ttm_fcf, ttm_ni)
    sbc_to_ni = _safe_div(ttm_sbc, ttm_ni)
    sbc_to_rev = _safe_div(ttm_sbc, ttm_rev)
    capex_to_da = _safe_div(abs(ttm_capex) if ttm_capex else None, ttm_da)

    d_to_e = _safe_div(total_debt, equity)
    nd_to_ebitda = None
    if net_cash is not None and net_cash < 0 and ttm_ebitda and ttm_ebitda > 0:
        nd_to_ebitda = (-net_cash) / ttm_ebitda
    int_cov = None
    if ttm_ebit is not None and interest is not None and interest != 0:
        int_cov = ttm_ebit / abs(interest)

    cur_ratio = _safe_div(cur_a, cur_l)
    quick_a = None
    if cur_a is not None:
        quick_a = cur_a - inv
    quick_r = _safe_div(quick_a, cur_l)

    ncav = None
    if cur_a is not None and tot_l is not None:
        ncav = cur_a - tot_l
    ncav_mcap = _safe_div(ncav, mcap)

    tbps = None
    if equity is not None and shares_out and shares_out > 0:
        tbps = (equity - goodwill - intang) / shares_out

    ev_ebitda = _safe_div(ev, ttm_ebitda)
    ev_ebit = _safe_div(ev, ttm_ebit)
    ev_fcf = _safe_div(ev, ttm_fcf)
    ev_sales = _safe_div(ev, ttm_rev)

    growth = _growth_from_annual_revenue(a_inc)
    g3 = growth.get("revenue_3y")
    peg = None
    if pe is not None and g3 is not None and g3 > 0:
        peg = pe / (g3 * 100)

    rev_row = _pick_row(a_inc, "Total Revenue", "Operating Revenue", "Revenue")
    if rev_row is not None and a_inc is not None and len(a_inc.columns) >= 2:
        ac = sorted(a_inc.columns, key=lambda c: pd.Timestamp(c).to_pydatetime(), reverse=False)
        y0 = _safe_float(rev_row.get(ac[-1]))
        y1 = _safe_float(rev_row.get(ac[-2]))
        growth["revenue_yoy"] = (
            _safe_div(y0 - y1, abs(y1)) if y0 is not None and y1 not in (None, 0) else None
        )

    latest_fy = None
    latest_annual_rev: float | None = None
    latest_annual_capex: float | None = None
    if a_inc is not None and not a_inc.empty:
        last_col_inc = sorted(a_inc.columns, key=lambda x: pd.Timestamp(x))[-1]
        latest_fy = int(pd.Timestamp(last_col_inc).year)
        rlast = _pick_row(a_inc, "Total Revenue", "Operating Revenue", "Revenue")
        if rlast is not None:
            latest_annual_rev = _cell(rlast, last_col_inc)
    if a_cf is not None and not a_cf.empty:
        last_col_cf = sorted(a_cf.columns, key=lambda x: pd.Timestamp(x))[-1]
        cx = _pick_row(a_cf, "Capital Expenditure")
        if cx is not None:
            latest_annual_capex = _cell(cx, last_col_cf)
    capex_to_rev_annual = _safe_div(
        abs(latest_annual_capex) if latest_annual_capex is not None else None,
        latest_annual_rev,
    )
    ttm_returned = None
    if ttm_div_paid is not None or ttm_buybacks is not None:
        ttm_returned = abs(ttm_div_paid or 0.0) + abs(ttm_buybacks or 0.0)
    sh_yld = _safe_div(ttm_returned, mcap)

    metrics: dict[str, Any] = {
        "valuation": {
            "price": price,
            "market_cap": mcap,
            "enterprise_value": ev,
            "net_cash": net_cash,
            "shares_outstanding": shares_out,
            "pe_ttm": pe,
            "peg": peg,
            "p_fcf": p_fcf,
            "p_book": pb,
            "p_sales": ps,
            "ev_ebitda": ev_ebitda,
            "ev_ebit": ev_ebit,
            "ev_fcf": ev_fcf,
            "ev_sales": ev_sales,
            "earnings_yield": earn_y,
            "owner_earnings_yield": oe_y,
            "fcf_yield": fcf_y,
            "dividend_yield": div_y,
        },
        "margins": {
            "gross": gross_m,
            "ebitda": ebitda_m,
            "ebit": ebit_m,
            "net": net_m,
            "fcf": fcf_m,
        },
        "returns": {
            "roic": roic,
            "roce": roce,
            "roe": roe,
            "roa": roa,
            "asset_turnover": asset_turn,
        },
        "quality": {
            "fcf_to_ni": fcf_to_ni,
            "sbc_to_ni": sbc_to_ni,
            "sbc_to_revenue": sbc_to_rev,
            "capex_to_da": capex_to_da,
        },
        "growth": growth,
        "balance_sheet": {
            "as_of": as_of,
            "cash_and_st_invest": cash_st,
            "total_debt": total_debt,
            "net_cash": net_cash,
            "total_assets": tot_a,
            "current_assets": cur_a,
            "current_liabilities": cur_l,
            "total_liabilities": tot_l,
            "total_equity": equity,
            "net_current_asset_value": ncav,
            "ncav_to_market_cap": ncav_mcap,
            "goodwill_and_intangibles": (goodwill or 0) + (intang or 0),
            "tangible_book_per_share": tbps,
            "debt_to_equity": d_to_e,
            "net_debt_to_ebitda": nd_to_ebitda,
            "interest_coverage": int_cov,
            "current_ratio": cur_ratio,
            "quick_ratio": quick_r,
        },
        "capital_allocation": {
            "fiscal_year": latest_fy,
            "capex": latest_annual_capex,
            "capex_to_revenue": capex_to_rev_annual,
            "sbc": ttm_sbc,
            "dividends_paid": ttm_div_paid,
            "buybacks": ttm_buybacks,
            "total_returned": ttm_returned,
            "shareholder_yield": sh_yld,
        },
        "dividends": {
            "annual_dps": annual_dps,
            "yield_": div_y,
            "payout_ratio": payout,
            "yield_basis": "ttm_cash_365d" if annual_dps is not None else None,
        },
        "ttm": {
            "revenue": ttm_rev,
            "gross_profit": ttm_gp,
            "operating_income": ttm_ebit,
            "net_income": ttm_ni,
            "da": ttm_da,
            "ebitda": ttm_ebitda,
            "cfo": ttm_cfo,
            "capex": ttm_capex,
            "fcf": ttm_fcf,
            "sbc": ttm_sbc,
            "rnd": None,
            "sga": None,
            "eps_diluted": ttm_eps,
            "shares_diluted": ttm_shares_avg,
            "dividends_paid": ttm_div_paid,
            "buybacks": ttm_buybacks,
        },
        "annual": _statement_rows_annual(a_inc, a_bs, a_cf),
        "quarterly": [],
        "fifty_two_week": {
            "low": _safe_float(info.get("fiftyTwoWeekLow")),
            "high": _safe_float(info.get("fiftyTwoWeekHigh")),
        },
    }

    # Quote block (Yahoo-only; no Finnhub fields)
    prev_c = _safe_float(info.get("previousClose"))
    q_out = {
        "price": price,
        "change": (price - prev_c) if price is not None and prev_c is not None else None,
        "change_percent": ((price - prev_c) / prev_c) if price is not None and prev_c not in (None, 0) else None,
        "previous_close": prev_c,
        "day_high": _safe_float(info.get("dayHigh")),
        "day_low": _safe_float(info.get("dayLow")),
        "day_open": _safe_float(info.get("open")),
        "timestamp": info.get("regularMarketTime"),
        "fifty_two_week_low": metrics["fifty_two_week"]["low"],
        "fifty_two_week_high": metrics["fifty_two_week"]["high"],
    }

    yinfo = yf_soft.company_info(sym) or {}

    region_label = {
        "kr": "Korea",
        "jp": "Japan",
        "eu": "Europe",
        "ca": "Canada",
        "hk": "Hong Kong",
        "sg": "Singapore",
        "in": "India",
        "br": "Brazil",
        "mx": "Mexico",
        "id": "Indonesia",
        "my": "Malaysia",
        "otc": "US OTC",
    }.get(region, "International")
    company = {
        "ticker": sym,
        "cik": "",
        "name": info.get("longName") or info.get("shortName") or sym,
        "exchange": info.get("exchange") or info.get("fullExchangeName"),
        "sic": None,
        "sic_description": None,
        "category": None,
        "fiscal_year_end": info.get("fiscalYearEnd"),
        "website": info.get("website"),
        "ipo_date": str(info.get("ipoDate")) if info.get("ipoDate") else None,
        "country": info.get("country"),
        # Yahoo quotes the listing in ``currency`` but statements are in
        # ``financialCurrency`` (e.g. NSRGY: USD price, CHF financials).
        # Surfaced so the data-quality panel can flag the mismatch.
        "quote_currency": info.get("currency"),
        "reporting_currency": info.get("financialCurrency"),
        "logo": None,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "description": info.get("longBusinessSummary") or yinfo.get("long_description"),
        "address": None,
        "phone": None,
        "ceo": yinfo.get("ceo"),
        "employees": yinfo.get("employees") or info.get("fullTimeEmployees"),
        "float_shares": yinfo.get("float_shares"),
        "float_pct": None,
        "insiders_pct": yinfo.get("held_percent_insiders"),
        "institutions_pct": yinfo.get("held_percent_institutions"),
        "institutions_float_pct": None,
        "institution_holders": None,
        "insider_net_buy_6m": None,
        "ex_dividend_date": yinfo.get("ex_dividend_date"),
        "dividend_yield_forward": yinfo.get("dividend_yield_forward"),
        "dividend_yield_5y_avg": yinfo.get("dividend_yield_5y_avg"),
        "pe_median_4y": None,
        "data_source": "yfinance_intl",
        "intl_region": region,
        "intl_region_label": region_label,
    }

    if company["float_shares"] and shares_out:
        try:
            company["float_pct"] = float(company["float_shares"]) / float(shares_out)
        except Exception:
            pass

    annual_rows = metrics.get("annual") or []
    fy_ends = [r["end"] for r in annual_rows if r.get("end")]
    fy_prices = yf_soft.adj_close_on_or_before(sym, fy_ends) if fy_ends else {}
    quality_payload = quality_from_annual_rows(
        annual_rows,
        years=INTL_QUALITY_HISTORY_YEARS,
    )
    quality_payload.pop("capital_allocation", None)
    quality_payload.pop("resilience", None)
    quality_payload.update(
        valuation_trends_from_annual_rows(
            annual_rows,
            fy_prices or None,
            years=INTL_QUALITY_HISTORY_YEARS,
        )
    )
    quality_payload["history_years"] = INTL_QUALITY_HISTORY_YEARS

    return {
        "company": company,
        "quote": q_out,
        "metrics": metrics,
        "quality": quality_payload,
        "valuation": {},
        "peers": [],
        "as_filed": None,
        "updated_at": date.today().isoformat(),
        "data_source": "yfinance_intl",
        "data_source_detail": f"Yahoo Finance only ({region_label}); not SEC EDGAR",
    }


def intl_screener_row(ticker: str, region: IntlRegion) -> dict[str, Any] | None:
    """Flatten metrics for :mod:`app.routes.screener` (same keys as SEC ``_row_for``)."""
    payload = build_intl_stock_payload(ticker, region)
    if not payload:
        return None
    return intl_row_from_payload(ticker, payload)


def intl_row_from_payload(ticker: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Flatten an already-built intl payload into a screener row.

    Split from :func:`intl_screener_row` so the fundamentals ingester can store
    the tear sheet AND the screener row from a single Yahoo fetch.
    """
    sym = ticker.strip().upper()
    m = payload["metrics"]
    v = m["valuation"]
    c = payload["company"]
    price = v.get("price")
    ft = m.get("fifty_two_week") or {}
    wk_low = ft.get("low")
    wk_high = ft.get("high")
    pct_above_52w_low: float | None = None
    if price is not None and wk_low is not None and wk_low > 0:
        pct_above_52w_low = (price - wk_low) / wk_low
    range_position_52w: float | None = None
    if (
        price is not None
        and wk_low is not None
        and wk_high is not None
        and wk_high > wk_low
    ):
        range_position_52w = (price - wk_low) / (wk_high - wk_low)
    price_ret_5y = yf_soft.share_price_return(sym, years=5)
    g = m.get("growth") or {}
    sma200, price_to_sma200 = yf_soft.sma_200(sym)
    row: dict[str, Any] = {
        "ticker": sym,
        "name": c.get("name") or sym,
        "price": price,
        "market_cap": m["valuation"]["market_cap"],
        "pe_ttm": m["valuation"]["pe_ttm"],
        "p_book": m["valuation"]["p_book"],
        "peg": m["valuation"]["peg"],
        "p_fcf": m["valuation"]["p_fcf"],
        "ev_ebitda": m["valuation"]["ev_ebitda"],
        "ev_ebit": m["valuation"]["ev_ebit"],
        "fcf_yield": m["valuation"]["fcf_yield"],
        "earnings_yield": m["valuation"]["earnings_yield"],
        "gross_margin": m["margins"]["gross"],
        "fcf_margin": m["margins"]["fcf"],
        "ebit_margin": m["margins"]["ebit"],
        "net_margin": m["margins"]["net"],
        "roic": m["returns"]["roic"],
        "roe": m["returns"]["roe"],
        "roa": m["returns"]["roa"],
        "revenue_3y": g.get("revenue_3y"),
        "revenue_5y": g.get("revenue_5y"),
        "eps_3y": g.get("eps_3y"),
        "eps_5y": g.get("eps_5y"),
        "fcf_3y": g.get("fcf_3y"),
        "fcf_5y": g.get("fcf_5y"),
        "fcf_positive_yoy_years": g.get("fcf_positive_yoy_years"),
        "fcf_to_ni": m["quality"]["fcf_to_ni"],
        "net_cash": m["valuation"]["net_cash"],
        "current_assets": m["balance_sheet"]["current_assets"],
        "total_liabilities": m["balance_sheet"]["total_liabilities"],
        "net_current_asset_value": m["balance_sheet"]["net_current_asset_value"],
        "ncav_to_market_cap": m["balance_sheet"]["ncav_to_market_cap"],
        "price_return_5y": price_ret_5y,
        "fifty_two_week_low": wk_low,
        "fifty_two_week_high": wk_high,
        "pct_above_52w_low": pct_above_52w_low,
        "range_position_52w": range_position_52w,
        "sma_200": sma200,
        "price_to_sma200": price_to_sma200,
        "data_source": "yfinance_intl",
        "statement_schema_version": 5,
    }
    # Parity with the SEC row: windowed CAGRs + derivable ratios so every
    # screener filter (Rev/EPS/FCF/EBITDA CAGR, P/S, EV/Sales, leverage,
    # liquidity, dividend, Graham, etc.) works on international names too.
    row.update(derivable_row_fields(m, price))
    return row
