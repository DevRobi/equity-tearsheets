"""Parse SEC's pre-rendered financial statements from a filing.

SEC automatically renders each 10-K/10-Q/20-F filing's primary financial
statements into structured HTML files (R1.htm, R2.htm, ... Rn.htm) inside
the filing's archive directory.  Each report's identity is declared in
``MetaLinks.json`` alongside the rendered HTML.

Using these gives us the statements **exactly as the filer published them**:
the filer's own line ordering, their chosen line-item labels, the period
headers they formatted, and the precise us-gaap (or custom) XBRL tag
they assigned to each line.  This bypasses the "which tag is canonical"
problem entirely - we just ask the filer.

We keep the original `app/sources/sec.py` pipeline (which converts
companyfacts XBRL into a normalized time series) for computation of
derived ratios.  The output of this module powers a parallel
"Statements as filed" view on the tear sheet.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from typing import Any

import httpx

from ..cache import amemoize, TTL_FILINGS
from ..config import settings
from . import sec as _sec


def _archive_headers() -> dict[str, str]:
    """Headers for fetches under www.sec.gov/Archives/..."""
    return {
        "User-Agent": settings.sec_user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": "www.sec.gov",
    }


# -------------------- filing discovery ---------------------------------------


async def recent_primary_filings(
    cik: str,
    form: str = "10-K",
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Return the newest primary filings for a form, newest first."""
    subs = await _sec.submissions(cik)
    recent = subs.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    accessions = recent.get("accessionNumber", [])
    dates = recent.get("filingDate", [])
    primary_docs = recent.get("primaryDocument", [])
    filings: list[dict[str, Any]] = []
    for i, filing_form in enumerate(forms):
        if filing_form != form:
            continue
        acc = accessions[i]
        acc_nodash = acc.replace("-", "")
        filings.append(
            {
                "accession": acc,
                "accession_nodash": acc_nodash,
                "filing_date": dates[i],
                "primary_doc": primary_docs[i],
                "form": filing_form,
                "archive_url": (
                    f"https://www.sec.gov/Archives/edgar/data/"
                    f"{int(cik)}/{acc_nodash}"
                ),
            }
        )
        if len(filings) >= limit:
            break
    return filings


async def latest_primary_filing(cik: str, form: str = "10-K") -> dict[str, Any] | None:
    """Return info about the most recent ``form`` submission for ``cik``.

    Includes the accession number, filing date, and the base URL of the
    filing's archive directory (where ``MetaLinks.json`` and ``R*.htm`` live).
    """
    filings = await recent_primary_filings(cik, form=form, limit=1)
    return filings[0] if filings else None


# -------------------- HTML parsing -------------------------------------------


@dataclass(slots=True)
class StatementLine:
    label: str
    concept: str | None   # e.g. "us-gaap:Revenues" (may be None for custom / grouping rows)
    values: list[float | None] = field(default_factory=list)
    is_total: bool = False   # style hint from SEC rendering (class="reu"/"rou")
    is_abstract: bool = False  # header/grouping row, no numeric value
    depth: int = 0


@dataclass(slots=True)
class RenderedStatement:
    title: str
    periods: list[str]
    periods_label: str | None        # e.g. "12 Months Ended"
    unit_hint: str | None            # e.g. "USD ($) - shares in Millions, $ in Millions"
    lines: list[StatementLine] = field(default_factory=list)


class _ReportHTMLParser(HTMLParser):
    """Parse one SEC-rendered statement HTML (R*.htm).

    The reports have a very stable shape: a single ``<table class="report">``
    with a header block (the title + period columns) followed by rows for
    each statement line.  Label cells have ``class="pl"`` and wrap an
    anchor whose onclick references ``defref_{prefix}_{ConceptName}`` which
    encodes the XBRL tag for that line.  Numeric cells are
    ``class="nump"`` (positive) or ``class="num"`` (rendered in parens for
    negatives).
    """

    # matches e.g. 'defref_us-gaap_Revenues'
    _CONCEPT_RE = re.compile(r"defref_([A-Za-z0-9\-]+)_([A-Za-z0-9]+)")

    def __init__(self) -> None:
        super().__init__()
        self.title: str = ""
        self.periods_label: str | None = None
        self.unit_hint: str | None = None
        self.periods: list[str] = []
        self.rows: list[StatementLine] = []
        self._depth = 0
        self._in_table = False
        self._in_header = False   # seen any <th>
        self._current_row: StatementLine | None = None
        self._current_cell: dict[str, Any] | None = None
        self._buf: list[str] = []
        self._first_header_seen = False

    # ---- low-level helpers
    def _text(self) -> str:
        s = "".join(self._buf).replace("\xa0", " ").strip()
        self._buf = []
        return re.sub(r"\s+", " ", s)

    def _class(self, attrs: list[tuple[str, str | None]]) -> str:
        for k, v in attrs:
            if k == "class" and v:
                return v
        return ""

    # ---- HTMLParser hooks
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        cls = self._class(attrs)
        if tag == "table" and "report" in cls:
            self._in_table = True
            return
        if not self._in_table:
            return
        if tag == "tr":
            if "re" in cls.split() or "ro" in cls.split() or "reu" in cls.split() or "rou" in cls.split():
                self._current_row = StatementLine(
                    label="",
                    concept=None,
                    is_total=("reu" in cls.split() or "rou" in cls.split()),
                )
            else:
                self._current_row = None
            self._first_header_seen = False
            return
        if tag == "th":
            self._current_cell = {"kind": "th", "cls": cls}
            self._buf = []
            return
        if tag == "td":
            self._current_cell = {"kind": "td", "cls": cls}
            self._buf = []
            return
        if tag == "a" and self._current_cell and self._current_cell.get("kind") == "td" and "pl" in self._current_cell["cls"]:
            # Extract concept from onclick
            onclick = ""
            for k, v in attrs:
                if k == "onclick" and v:
                    onclick = v
                    break
            m = self._CONCEPT_RE.search(onclick)
            if m and self._current_row is not None and self._current_row.concept is None:
                prefix, name = m.group(1), m.group(2)
                self._current_row.concept = f"{prefix}:{name}"
            return
        if tag == "strong" and self._current_cell and self._current_cell.get("kind") == "td" and "pl" in self._current_cell["cls"]:
            if self._current_row is not None:
                self._current_row.is_abstract = True
            return

    def handle_endtag(self, tag: str) -> None:
        if not self._in_table:
            return
        if tag == "table":
            self._in_table = False
            return
        if tag == "th" and self._current_cell is not None:
            text = self._text()
            cls = self._current_cell["cls"].split()
            if "tl" in cls:
                # top-left: title + periods_label
                # Example: "Consolidated Statements of Income - USD ($) shares in Millions, $ in Millions"
                self.title = text
            elif "th" in cls:
                if not self._first_header_seen:
                    # First <th class="th"> is the periods-label row (colspan > 1)
                    # Subsequent ones are the period headers.
                    if re.search(r"\bMonths? Ended\b|\bat\b", text, re.I) and len(text) < 40 and not re.search(r"\d{4}", text):
                        self.periods_label = text
                        self._first_header_seen = True
                    else:
                        self.periods.append(text)
                        self._first_header_seen = True
                else:
                    self.periods.append(text)
            self._current_cell = None
            return
        if tag == "td" and self._current_cell is not None:
            text = self._text()
            cls = self._current_cell["cls"].split()
            if "pl" in cls:
                # label cell
                if self._current_row is not None and not self._current_row.label:
                    self._current_row.label = text
            elif "nump" in cls or "num" in cls:
                # numeric cell
                val = _parse_number(text, negative="num" in cls)
                if self._current_row is not None:
                    self._current_row.values.append(val)
            elif "text" in cls:
                if self._current_row is not None:
                    self._current_row.values.append(None)
            self._current_cell = None
            return
        if tag == "tr":
            if self._current_row is not None and (self._current_row.label or self._current_row.values):
                self.rows.append(self._current_row)
            self._current_row = None
            return

    def handle_data(self, data: str) -> None:
        if self._current_cell is not None:
            self._buf.append(data)


def _parse_number(text: str, *, negative: bool = False) -> float | None:
    """Parse a rendered cell like ``"$ 215,938"``, ``"(259)"``, or ``"—"``.

    The ``negative`` flag is set when the cell used ``class="num"`` which is
    SEC's signal that the value was rendered in parentheses.
    """
    t = text.strip()
    if not t or t in ("—", "-", "–"):
        return None
    t = t.replace("$", "").replace(",", "").strip()
    # Parentheses indicate negative
    paren = False
    if t.startswith("(") and t.endswith(")"):
        paren = True
        t = t[1:-1]
    try:
        v = float(t)
    except ValueError:
        return None
    if paren or negative:
        v = -abs(v)
    return v


def parse_report_html(html: str) -> RenderedStatement:
    """Parse a single ``R*.htm`` file into a :class:`RenderedStatement`."""
    p = _ReportHTMLParser()
    # Strip the <DOCUMENT>...<TEXT> wrapper SEC wraps around the HTML
    start = html.find("<html")
    if start > 0:
        html = html[start:]
    p.feed(html)
    # Split title into title / unit hint (after the " - " or ", ")
    title = p.title
    unit_hint: str | None = None
    # Pattern: "Consolidated Statements of Income - USD ($) shares in Millions, $ in Millions"
    m = re.match(r"(.+?)\s*-\s*(.+)", title)
    if m:
        title, unit_hint = m.group(1).strip(), m.group(2).strip()
    return RenderedStatement(
        title=title or "Statement",
        periods=p.periods,
        periods_label=p.periods_label,
        unit_hint=unit_hint,
        lines=p.rows,
    )


# -------------------- orchestration ------------------------------------------


# Keywords we use to classify which R*.htm file is which statement.
_STATEMENT_KEYWORDS = [
    ("income", ["statement of operations", "statements of operations", "statement of income",
                "statements of income", "income statement"]),
    ("balance_sheet", ["balance sheet", "balance sheets", "statement of financial position",
                       "statements of financial position", "statement of financial condition",
                       "statements of financial condition"]),
    ("cash_flow", ["cash flow", "cash flows"]),
    ("equity", ["shareholders' equity", "stockholders' equity", "shareholders equity",
                "stockholders equity"]),
    ("comprehensive", ["comprehensive income"]),
]


def _classify_short_name(short_name: str) -> str | None:
    s = short_name.lower()
    if "parenthetical" in s:
        return None
    # If it's clearly a detail-level table (often contains parentheses and "Detail"), skip.
    if "detail" in s:
        return None
    # Skip schedule/footnote tables.
    if re.search(r"\bschedule\b|\btable\b|\bdetail", s):
        return None
    for key, keywords in _STATEMENT_KEYWORDS:
        for kw in keywords:
            if kw in s:
                return key
    return None


async def _fetch_rendered_filing(
    client: httpx.AsyncClient,
    filing: dict[str, Any],
) -> dict[str, Any] | None:
    base = filing["archive_url"]
    response = await client.get(f"{base}/MetaLinks.json")
    if response.status_code != 200:
        return None
    meta = response.json()
    instances = meta.get("instance", {}) or {}
    wanted_statements: dict[str, str] = {}
    wanted_titles: dict[str, str] = {}
    for _, inst in instances.items():
        reports = inst.get("report", {}) or {}
        for report_key, report in reports.items():
            if not isinstance(report, dict) or report.get("menuCat") != "Statements":
                continue
            short = report.get("shortName") or ""
            key = _classify_short_name(short)
            if not key or key in wanted_statements:
                continue
            wanted_statements[key] = f"{report_key}.htm"
            wanted_titles[key] = short
        if wanted_statements:
            break

    statements: dict[str, Any] = {}
    for key, filename in wanted_statements.items():
        rendered_response = await client.get(f"{base}/{filename}")
        if rendered_response.status_code != 200:
            continue
        stmt = parse_report_html(rendered_response.text)
        statements[key] = {
            "title": stmt.title or wanted_titles.get(key, key),
            "periods_label": stmt.periods_label,
            "unit_hint": stmt.unit_hint,
            "periods": stmt.periods,
            "lines": [
                {
                    "label": line.label,
                    "concept": line.concept,
                    "values": line.values,
                    "is_total": line.is_total,
                    "is_abstract": line.is_abstract,
                }
                for line in stmt.lines
            ],
        }
    return {"filing": filing, "statements": statements}


def _period_year(label: str) -> int | None:
    years = re.findall(r"\b(?:19|20)\d{2}\b", label)
    return int(years[-1]) if years else None


def _unit_scale(unit_hint: str | None) -> float:
    hint = (unit_hint or "").lower()
    if "in billions" in hint:
        return 1e9
    if "in millions" in hint:
        return 1e6
    if "in thousands" in hint:
        return 1e3
    return 1.0


def _line_key(line: dict[str, Any]) -> str:
    concept = line.get("concept")
    if concept:
        return f"concept:{concept}"
    label = re.sub(r"\s+", " ", str(line.get("label") or "")).strip().lower()
    return f"label:{label}"


def _merge_statement_history(
    filings: list[dict[str, Any]],
    years: int = 5,
) -> dict[str, Any] | None:
    """Merge overlapping annual filing columns into one five-year view."""
    if not filings:
        return None
    latest = filings[0]
    statement_keys: list[str] = []
    for filing in filings:
        for key in filing.get("statements", {}):
            if key not in statement_keys:
                statement_keys.append(key)

    merged_statements: dict[str, Any] = {}
    for statement_key in statement_keys:
        history = [
            filing["statements"][statement_key]
            for filing in filings
            if statement_key in filing.get("statements", {})
        ]
        if not history:
            continue
        latest_statement = history[0]
        period_labels: dict[int, str] = {}
        for statement in history:
            for period in statement.get("periods", []):
                period_year = _period_year(str(period))
                if period_year is not None:
                    period_labels.setdefault(period_year, str(period))
        selected_years = sorted(period_labels, reverse=True)[:years]
        if not selected_years:
            merged_statements[statement_key] = latest_statement
            continue

        target_scale = _unit_scale(latest_statement.get("unit_hint"))
        row_order: list[str] = []
        rows: dict[str, dict[str, Any]] = {}
        for statement in history:
            source_scale = _unit_scale(statement.get("unit_hint"))
            statement_periods = statement.get("periods", [])
            period_years = [_period_year(str(period)) for period in statement_periods]
            for line in statement.get("lines", []):
                key = _line_key(line)
                if key not in rows:
                    row_order.append(key)
                    rows[key] = {
                        "label": line.get("label") or "",
                        "concept": line.get("concept"),
                        "is_total": bool(line.get("is_total")),
                        "is_abstract": bool(line.get("is_abstract")),
                        "values_by_year": {},
                    }
                row = rows[key]
                values = line.get("values", [])
                for index, period_year in enumerate(period_years):
                    if period_year not in selected_years or index >= len(values):
                        continue
                    value = values[index]
                    if value is None or period_year in row["values_by_year"]:
                        continue
                    row["values_by_year"][period_year] = (
                        float(value) * source_scale / target_scale
                    )

        merged_lines = []
        for key in row_order:
            row = rows[key]
            merged_lines.append(
                {
                    "label": row["label"],
                    "concept": row["concept"],
                    "values": [
                        row["values_by_year"].get(period_year)
                        for period_year in selected_years
                    ],
                    "is_total": row["is_total"],
                    "is_abstract": row["is_abstract"],
                }
            )
        merged_statements[statement_key] = {
            "title": latest_statement.get("title"),
            "periods_label": latest_statement.get("periods_label"),
            "unit_hint": latest_statement.get("unit_hint"),
            "periods": [period_labels[period_year] for period_year in selected_years],
            "lines": merged_lines,
        }

    return {
        "filing": latest["filing"],
        "statements": merged_statements,
    }


_BALANCE_ANNUAL_FIELDS = {
    "Assets": "assets",
    "StockholdersEquity": "equity",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": "equity",
    "CashAndCashEquivalentsAtCarryingValue": "cash",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents": "cash",
    "Cash": "cash",
    "ShortTermInvestments": "short_term_investments",
    "MarketableSecuritiesCurrent": "short_term_investments",
    "AvailableForSaleSecuritiesDebtSecuritiesCurrent": "short_term_investments",
    "AccountsReceivableNetCurrent": "receivables",
    "ReceivablesNetCurrent": "receivables",
    "InventoryNet": "inventory",
    "AssetsCurrent": "current_assets",
    "PropertyPlantAndEquipmentNet": "ppe",
    "Goodwill": "goodwill",
    "IntangibleAssetsNetExcludingGoodwill": "intangibles",
    "FiniteLivedIntangibleAssetsNet": "intangibles",
    "AccountsPayableCurrent": "accounts_payable",
    "AccountsPayableAndAccruedLiabilitiesCurrent": "accounts_payable",
    "LiabilitiesCurrent": "current_liabilities",
    "ShortTermBorrowings": "short_term_debt",
    "LongTermDebtCurrent": "short_term_debt",
    "DebtCurrent": "short_term_debt",
    "CommercialPaper": "short_term_debt",
    "LongTermDebtNoncurrent": "long_term_debt",
    "LongTermDebt": "long_term_debt",
    "DebtLongtermAndShorttermCombinedAmount": "total_debt",
    "RetainedEarningsAccumulatedDeficit": "retained_earnings",
    "RetainedEarningsUnappropriated": "retained_earnings",
    "Liabilities": "total_liabilities",
}


def _period_label(end: str, fallback_year: int) -> str:
    try:
        parsed = date.fromisoformat(end)
        return f"{parsed.strftime('%b')}. {parsed.day}, {parsed.year}"
    except (TypeError, ValueError):
        return str(fallback_year)


def backfill_balance_history(
    payload: dict[str, Any] | None,
    annual_rows: list[dict[str, Any]],
    years: int = 5,
) -> dict[str, Any] | None:
    """Fill missing annual balance columns from normalized CompanyFacts rows."""
    if not payload:
        return payload
    balance = payload.get("statements", {}).get("balance_sheet")
    if not balance:
        return payload

    annual_by_year: dict[int, dict[str, Any]] = {}
    for row in annual_rows:
        if not any(
            row.get(field) is not None
            for field in ("assets", "equity", "cash", "total_liabilities")
        ):
            continue
        try:
            row_year = int(str(row.get("end") or row.get("fy"))[:4])
        except (TypeError, ValueError):
            continue
        annual_by_year[row_year] = row

    existing_periods = [str(period) for period in balance.get("periods", [])]
    existing_years = [_period_year(period) for period in existing_periods]
    target_years = sorted(
        {year for year in existing_years if year is not None} | set(annual_by_year),
        reverse=True,
    )[:years]
    if len(target_years) <= len(existing_periods):
        return payload

    labels_by_year = {
        period_year: period
        for period, period_year in zip(existing_periods, existing_years)
        if period_year is not None
    }
    balance["periods"] = [
        labels_by_year.get(
            period_year,
            _period_label(
                str(annual_by_year.get(period_year, {}).get("end") or ""),
                period_year,
            ),
        )
        for period_year in target_years
    ]

    scale = _unit_scale(balance.get("unit_hint"))
    for line in balance.get("lines", []):
        values_by_year = {
            period_year: line.get("values", [])[index]
            for index, period_year in enumerate(existing_years)
            if period_year is not None and index < len(line.get("values", []))
        }
        concept_name = str(line.get("concept") or "").split(":")[-1]
        annual_field = _BALANCE_ANNUAL_FIELDS.get(concept_name)
        values: list[float | None] = []
        for period_year in target_years:
            existing_value = values_by_year.get(period_year)
            if existing_value is not None:
                values.append(existing_value)
                continue
            annual_value = (
                annual_by_year.get(period_year, {}).get(annual_field)
                if annual_field
                else None
            )
            values.append(
                float(annual_value) / scale if annual_value is not None else None
            )
        line["values"] = values
    return payload


async def fetch_filing_statements(cik: str, form: str = "10-K") -> dict[str, Any] | None:
    """Fetch filing-native statements with five annual years when available."""
    async def _compute() -> dict[str, Any] | None:
        is_annual = form in {"10-K", "20-F", "40-F"}
        filings = await recent_primary_filings(
            cik,
            form=form,
            limit=5 if is_annual else 1,
        )
        if not filings:
            return None
        rendered_filings: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=30, headers=_archive_headers()) as client:
            for filing in filings:
                try:
                    rendered = await _fetch_rendered_filing(client, filing)
                except (httpx.HTTPError, ValueError):
                    rendered = None
                if rendered:
                    rendered_filings.append(rendered)
        if not rendered_filings:
            return None
        if is_annual:
            return _merge_statement_history(rendered_filings, years=5)
        return rendered_filings[0]

    return await amemoize(
        f"sec:rendered:v4:{cik}:{form}",
        _compute,
        ttl=TTL_FILINGS,
    )
