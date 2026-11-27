"use client";

import {
  fmtMoney,
  fmtMoneyFull,
  fmtMultiple,
  fmtNumber,
  fmtPercent,
} from "@/lib/format";

export type AlertMetricKind =
  | "money"
  | "price"
  | "multiple"
  | "percent"
  | "percentPoints"
  | "integer"
  | "number";

export type AlertMetric = {
  path: string;
  label: string;
  section: string;
  kind: AlertMetricKind;
};

export type AlertOperator = "lt" | "lte" | "gt" | "gte";

export const ALERT_OPERATORS: Array<{ value: AlertOperator; label: string; phrase: string }> = [
  { value: "lt", label: "Falls below", phrase: "is below" },
  { value: "lte", label: "At or below", phrase: "is at or below" },
  { value: "gt", label: "Rises above", phrase: "is above" },
  { value: "gte", label: "At or above", phrase: "is at or above" },
];

export const ALERT_METRICS: AlertMetric[] = [
  metric("Price", "quote.price", "Price", "price"),
  metric("Price", "quote.previous_close", "Previous Close", "price"),
  metric("Price", "quote.day_high", "Day High", "price"),
  metric("Price", "quote.day_low", "Day Low", "price"),
  metric("Price", "metrics.fifty_two_week.low", "52W Low", "price"),
  metric("Price", "metrics.fifty_two_week.high", "52W High", "price"),

  metric("Valuation", "metrics.valuation.pe_ttm", "P/E TTM", "multiple"),
  metric("Valuation", "metrics.valuation.p_fcf", "P/FCF", "multiple"),
  metric("Valuation", "metrics.valuation.p_book", "P/B", "multiple"),
  metric("Valuation", "metrics.valuation.peg", "PEG", "number"),
  metric("Valuation", "metrics.valuation.p_sales", "P/Sales", "multiple"),
  metric("Valuation", "metrics.valuation.ev_ebitda", "EV/EBITDA", "multiple"),
  metric("Valuation", "metrics.valuation.ev_ebit", "EV/EBIT", "multiple"),
  metric("Valuation", "metrics.valuation.ev_fcf", "EV/FCF", "multiple"),
  metric("Valuation", "metrics.valuation.ev_sales", "EV/Sales", "multiple"),
  metric("Valuation", "metrics.valuation.earnings_yield", "Earnings Yield", "percent"),
  metric("Valuation", "metrics.valuation.fcf_yield", "FCF Yield", "percent"),
  metric("Valuation", "metrics.valuation.owner_earnings_yield", "Owner Earnings Yield", "percent"),
  metric("Valuation", "metrics.valuation.dividend_yield", "Dividend Yield", "percent"),
  metric("Valuation", "metrics.valuation.market_cap", "Market Cap", "money"),
  metric("Valuation", "metrics.valuation.enterprise_value", "Enterprise Value", "money"),
  metric("Valuation", "metrics.valuation.net_cash", "Net Cash", "money"),

  metric("Margins", "metrics.margins.gross", "Gross Margin", "percent"),
  metric("Margins", "metrics.margins.ebitda", "EBITDA Margin", "percent"),
  metric("Margins", "metrics.margins.ebit", "EBIT Margin", "percent"),
  metric("Margins", "metrics.margins.net", "Net Margin", "percent"),
  metric("Margins", "metrics.margins.fcf", "FCF Margin", "percent"),

  metric("Returns", "metrics.returns.roic", "ROIC", "percent"),
  metric("Returns", "metrics.returns.roce", "ROCE", "percent"),
  metric("Returns", "metrics.returns.roe", "ROE", "percent"),
  metric("Returns", "metrics.returns.roa", "ROA", "percent"),
  metric("Returns", "metrics.returns.asset_turnover", "Asset Turnover", "multiple"),

  metric("Cash Conversion", "metrics.quality.fcf_to_ni", "FCF / Net Income", "percent"),
  metric("Cash Conversion", "metrics.quality.sbc_to_ni", "SBC / Net Income", "percent"),
  metric("Cash Conversion", "metrics.quality.sbc_to_revenue", "SBC / Revenue", "percent"),
  metric("Cash Conversion", "metrics.quality.capex_to_da", "Capex / D&A", "multiple"),

  metric("Growth", "metrics.growth.revenue_1y", "Revenue 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_3y", "Revenue 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_5y", "Revenue 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_1y", "EPS 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_3y", "EPS 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.eps_5y", "EPS 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_1y", "FCF 1Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_3y", "FCF 3Y CAGR", "percent"),
  metric("Growth", "metrics.growth.fcf_5y", "FCF 5Y CAGR", "percent"),
  metric("Growth", "metrics.growth.revenue_yoy", "Revenue YoY", "percent"),
  metric("Growth", "metrics.growth.fcf_positive_yoy_years", "FCF YoY Increases", "integer"),

  metric("Balance Sheet", "metrics.balance_sheet.cash_and_st_invest", "Cash & ST Investments", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_debt", "Total Debt", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.net_cash", "Net Cash / Debt", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_assets", "Total Assets", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_liabilities", "Total Liabilities", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.total_equity", "Total Equity", "money"),
  metric("Balance Sheet", "metrics.balance_sheet.ncav_to_market_cap", "NCAV / Market Cap", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.tangible_book_per_share", "Tangible Book / Share", "price"),
  metric("Balance Sheet", "metrics.balance_sheet.debt_to_equity", "Debt / Equity", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.net_debt_to_ebitda", "Net Debt / EBITDA", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.interest_coverage", "Interest Coverage", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.current_ratio", "Current Ratio", "multiple"),
  metric("Balance Sheet", "metrics.balance_sheet.quick_ratio", "Quick Ratio", "multiple"),

  metric("Capital Allocation", "metrics.capital_allocation.capex_to_revenue", "Capex / Revenue", "percent"),
  metric("Capital Allocation", "metrics.capital_allocation.shareholder_yield", "Shareholder Yield", "percent"),
  metric("Dividends", "metrics.dividends.annual_dps", "TTM DPS", "price"),
  metric("Dividends", "metrics.dividends.yield_", "Dividend Yield", "percent"),
  metric("Dividends", "metrics.dividends.payout_ratio", "Payout Ratio", "percent"),

  metric("TTM Statement", "metrics.ttm.revenue", "Revenue TTM", "money"),
  metric("TTM Statement", "metrics.ttm.net_income", "Net Income TTM", "money"),
  metric("TTM Statement", "metrics.ttm.ebitda", "EBITDA TTM", "money"),
  metric("TTM Statement", "metrics.ttm.cfo", "CFO TTM", "money"),
  metric("TTM Statement", "metrics.ttm.capex", "Capex TTM", "money"),
  metric("TTM Statement", "metrics.ttm.fcf", "FCF TTM", "money"),
  metric("TTM Statement", "metrics.ttm.eps_diluted", "EPS Diluted TTM", "number"),
];

const METRIC_BY_PATH = new Map(ALERT_METRICS.map((item) => [item.path, item]));

export function getAlertMetric(path: string): AlertMetric {
  return METRIC_BY_PATH.get(path) ?? metric("Custom", path, labelForPath(path), "number");
}

export function getPathValue(source: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((value, part) => {
    if (value == null || typeof value !== "object") return undefined;
    return (value as Record<string, unknown>)[part];
  }, source);
}

export function formatMetricValue(value: unknown, metricDef: AlertMetric): string {
  if (value == null || (typeof value === "number" && Number.isNaN(value))) return "-";
  if (typeof value === "string") return metricDef.kind === "integer" ? value : value.trim() || "-";
  if (typeof value !== "number") return "-";

  switch (metricDef.kind) {
    case "money":
      return fmtMoney(value);
    case "price":
      return fmtMoneyFull(value);
    case "multiple":
      return fmtMultiple(value);
    case "percent":
      return fmtPercent(value);
    case "percentPoints":
      return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
    case "integer":
      return value.toLocaleString("en-US", { maximumFractionDigits: 0 });
    case "number":
    default:
      return fmtNumber(value, 2);
  }
}

export function formatThreshold(value: number, metricDef: AlertMetric): string {
  return formatMetricValue(value, metricDef);
}

export function thresholdInputToStored(input: string, metricDef: AlertMetric): number | null {
  const cleaned = input.replace(/[$,%x]/gi, "").trim();
  if (!cleaned) return null;
  const parsed = Number(cleaned);
  if (!Number.isFinite(parsed)) return null;
  return metricDef.kind === "percent" ? parsed / 100 : parsed;
}

export function thresholdStoredToInput(value: number | null | undefined, metricDef: AlertMetric): string {
  if (value == null || !Number.isFinite(value)) return "";
  const display = metricDef.kind === "percent" ? value * 100 : value;
  return Number.isInteger(display) ? String(display) : String(Number(display.toFixed(4)));
}

export function thresholdSuffix(metricDef: AlertMetric): string {
  if (metricDef.kind === "percent" || metricDef.kind === "percentPoints") return "%";
  if (metricDef.kind === "multiple") return "x";
  if (metricDef.kind === "price" || metricDef.kind === "money") return "$";
  return "";
}

export function evaluateAlert(value: unknown, operator: AlertOperator, threshold: number): boolean | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  if (operator === "lt") return value < threshold;
  if (operator === "lte") return value <= threshold;
  if (operator === "gt") return value > threshold;
  return value >= threshold;
}

export function operatorPhrase(operator: AlertOperator): string {
  return ALERT_OPERATORS.find((item) => item.value === operator)?.phrase ?? "meets";
}

function metric(section: string, path: string, label: string, kind: AlertMetricKind): AlertMetric {
  return { section, path, label, kind };
}

function labelForPath(path: string): string {
  const key = path.split(".").pop() || path;
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (match) => match.toUpperCase())
    .replace(/\bTtm\b/g, "TTM")
    .replace(/\bFcf\b/g, "FCF")
    .replace(/\bEbitda\b/g, "EBITDA")
    .replace(/\bEbit\b/g, "EBIT")
    .replace(/\bRoic\b/g, "ROIC")
    .replace(/\bRoe\b/g, "ROE")
    .replace(/\bRoa\b/g, "ROA")
    .replace(/\bSbc\b/g, "SBC")
    .replace(/\bNcav\b/g, "NCAV")
    .replace(/\bDps\b/g, "DPS")
    .replace(/\bYoy\b/g, "YoY");
}
