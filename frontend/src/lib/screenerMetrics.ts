export type ScreenerMetricKind = "multiple" | "percent" | "money" | "count";

export type ScreenerMetric = {
  field: string;
  label: string;
  group: string;
  kind: ScreenerMetricKind;
  cagr?: boolean;
  yearWindow?: {
    maxYears: number;
    defaultYears: number;
  };
  aliases?: string[];
};

export const SCREENER_METRICS: ScreenerMetric[] = [
  { field: "price", label: "Stock Price", group: "Price & Performance", kind: "money", aliases: ["price"] },
  { field: "market_cap", label: "Market Cap", group: "Price & Performance", kind: "money" },
  { field: "enterprise_value", label: "Enterprise Value", group: "Price & Performance", kind: "money", aliases: ["EV"] },
  { field: "shares_outstanding", label: "Shares Outstanding", group: "Price & Performance", kind: "count", aliases: ["shares"] },
  { field: "fifty_two_week_low", label: "52-Week Low Price", group: "Price & Performance", kind: "money" },
  { field: "fifty_two_week_high", label: "52-Week High Price", group: "Price & Performance", kind: "money" },
  { field: "pct_above_52w_low", label: "Price Change 52W Low", group: "Price & Performance", kind: "percent", aliases: ["percent above 52 week low"] },
  { field: "range_position_52w", label: "Position in 52W Range", group: "Price & Performance", kind: "percent" },
  { field: "price_return_5y", label: "Price Change 5Y", group: "Price & Performance", kind: "percent", aliases: ["5 year return"] },
  { field: "sma_200", label: "200-Day Moving Average", group: "Price & Performance", kind: "money", aliases: ["200 DMA"] },
  { field: "price_to_sma200", label: "Price / 200-Day MA", group: "Price & Performance", kind: "multiple", aliases: ["price change 200 day moving average"] },

  { field: "pe_ttm", label: "PE Ratio", group: "Valuation", kind: "multiple", aliases: ["P/E"] },
  { field: "p_book", label: "PB Ratio", group: "Valuation", kind: "multiple", aliases: ["P/B"] },
  { field: "p_sales", label: "PS Ratio", group: "Valuation", kind: "multiple", aliases: ["P/S"] },
  { field: "p_fcf", label: "P/FCF Ratio", group: "Valuation", kind: "multiple" },
  { field: "p_ocf", label: "P/OCF Ratio", group: "Valuation", kind: "multiple", aliases: ["price operating cash flow"] },
  { field: "price_to_ebitda", label: "Price / EBITDA", group: "Valuation", kind: "multiple" },
  { field: "price_to_tangible_book", label: "Price / Tangible Book", group: "Valuation", kind: "multiple", aliases: ["PTBV"] },
  { field: "peg", label: "PEG Ratio", group: "Valuation", kind: "multiple" },
  { field: "ev_sales", label: "EV / Sales", group: "Valuation", kind: "multiple" },
  { field: "ev_earnings", label: "EV / Earnings", group: "Valuation", kind: "multiple" },
  { field: "ev_ebitda", label: "EV / EBITDA", group: "Valuation", kind: "multiple" },
  { field: "ev_ebit", label: "EV / EBIT", group: "Valuation", kind: "multiple" },
  { field: "ev_fcf", label: "EV / FCF", group: "Valuation", kind: "multiple" },
  { field: "earnings_yield", label: "Earnings Yield", group: "Valuation", kind: "percent" },
  { field: "fcf_yield", label: "FCF Yield", group: "Valuation", kind: "percent" },
  { field: "fcf_ev_yield", label: "FCF / EV Yield", group: "Valuation", kind: "percent" },
  { field: "owner_earnings_yield", label: "Owner Earnings Yield", group: "Valuation", kind: "percent" },
  { field: "price_to_graham", label: "Price / Graham Number", group: "Valuation", kind: "multiple" },
  { field: "ncav_to_market_cap", label: "NCAV / Market Cap", group: "Valuation", kind: "multiple" },

  { field: "revenue", label: "Revenue", group: "Income & Cash Flow", kind: "money", aliases: ["sales"] },
  { field: "gross_profit", label: "Gross Profit", group: "Income & Cash Flow", kind: "money" },
  { field: "operating_income", label: "Operating Income / EBIT", group: "Income & Cash Flow", kind: "money" },
  { field: "net_income", label: "Net Income", group: "Income & Cash Flow", kind: "money" },
  { field: "eps_diluted", label: "Diluted EPS", group: "Income & Cash Flow", kind: "money", aliases: ["earnings per share"] },
  { field: "ebitda", label: "EBITDA", group: "Income & Cash Flow", kind: "money" },
  { field: "operating_cash_flow", label: "Operating Cash Flow", group: "Income & Cash Flow", kind: "money", aliases: ["OCF", "CFO"] },
  { field: "depreciation_amortization", label: "Depreciation & Amortization", group: "Income & Cash Flow", kind: "money", aliases: ["D&A"] },
  { field: "capital_expenditures", label: "Capital Expenditures", group: "Income & Cash Flow", kind: "money", aliases: ["capex"] },
  { field: "free_cash_flow", label: "Free Cash Flow", group: "Income & Cash Flow", kind: "money", aliases: ["FCF"] },
  { field: "fcf_per_share", label: "FCF / Share", group: "Income & Cash Flow", kind: "money" },
  { field: "stock_based_compensation", label: "Stock-Based Compensation", group: "Income & Cash Flow", kind: "money", aliases: ["SBC"] },
  { field: "research_development", label: "Research & Development", group: "Income & Cash Flow", kind: "money", aliases: ["R&D"] },

  { field: "gross_margin", label: "Gross Margin", group: "Margins & Quality", kind: "percent" },
  { field: "ebitda_margin", label: "EBITDA Margin", group: "Margins & Quality", kind: "percent" },
  { field: "ebit_margin", label: "Operating / EBIT Margin", group: "Margins & Quality", kind: "percent" },
  { field: "net_margin", label: "Profit / Net Margin", group: "Margins & Quality", kind: "percent" },
  { field: "fcf_margin", label: "FCF Margin", group: "Margins & Quality", kind: "percent" },
  { field: "fcf_to_ni", label: "FCF / Net Income", group: "Margins & Quality", kind: "percent" },
  { field: "sbc_to_revenue", label: "SBC / Revenue", group: "Margins & Quality", kind: "percent" },

  { field: "revenue_cagr", label: "Revenue CAGR", group: "Growth", kind: "percent", cagr: true, aliases: ["revenue growth", "sales growth"] },
  { field: "eps_cagr", label: "EPS CAGR", group: "Growth", kind: "percent", cagr: true, aliases: ["EPS growth"] },
  { field: "fcf_cagr", label: "FCF CAGR", group: "Growth", kind: "percent", cagr: true, aliases: ["free cash flow growth"] },
  { field: "ebitda_cagr", label: "EBITDA CAGR", group: "Growth", kind: "percent", cagr: true },
  { field: "revenue_yoy", label: "Revenue Growth YoY", group: "Growth", kind: "percent" },
  { field: "revenue_3y", label: "Revenue Growth 3Y", group: "Growth", kind: "percent" },
  { field: "revenue_5y", label: "Revenue Growth 5Y", group: "Growth", kind: "percent" },
  { field: "eps_3y", label: "EPS Growth 3Y", group: "Growth", kind: "percent" },
  { field: "eps_5y", label: "EPS Growth 5Y", group: "Growth", kind: "percent" },
  { field: "fcf_3y", label: "FCF Growth 3Y", group: "Growth", kind: "percent" },
  { field: "fcf_5y", label: "FCF Growth 5Y", group: "Growth", kind: "percent" },
  {
    field: "share_buyback",
    label: "Share Buyback",
    group: "Growth",
    kind: "percent",
    yearWindow: { maxYears: 5, defaultYears: 1 },
    aliases: ["shares change", "shares outstanding", "dilution", "buybacks"],
  },
  { field: "fcf_positive_yoy_years", label: "FCF Growth Years", group: "Growth", kind: "count" },

  { field: "total_cash", label: "Total Cash", group: "Balance Sheet", kind: "money" },
  { field: "total_debt", label: "Total Debt", group: "Balance Sheet", kind: "money" },
  { field: "net_cash", label: "Net Cash (Debt)", group: "Balance Sheet", kind: "money" },
  { field: "cash_to_market_cap", label: "Cash / Market Cap", group: "Balance Sheet", kind: "percent" },
  { field: "total_assets", label: "Total Assets", group: "Balance Sheet", kind: "money" },
  { field: "total_equity", label: "Shareholders' Equity", group: "Balance Sheet", kind: "money", aliases: ["book value"] },
  { field: "book_value_per_share", label: "Book Value Per Share", group: "Balance Sheet", kind: "money" },
  { field: "tangible_book_value", label: "Tangible Book Value", group: "Balance Sheet", kind: "money" },
  { field: "tangible_book_per_share", label: "Tangible Book Value Per Share", group: "Balance Sheet", kind: "money", aliases: ["TBV per share"] },
  { field: "property_plant_equipment", label: "Property, Plant & Equipment", group: "Balance Sheet", kind: "money", aliases: ["PP&E"] },
  { field: "goodwill_and_intangibles", label: "Goodwill & Intangibles", group: "Balance Sheet", kind: "money" },
  { field: "current_assets", label: "Current Assets", group: "Balance Sheet", kind: "money" },
  { field: "long_term_assets", label: "Long-Term Assets", group: "Balance Sheet", kind: "money" },
  { field: "current_liabilities", label: "Current Liabilities", group: "Balance Sheet", kind: "money" },
  { field: "long_term_liabilities", label: "Long-Term Liabilities", group: "Balance Sheet", kind: "money" },
  { field: "total_liabilities", label: "Total Liabilities", group: "Balance Sheet", kind: "money" },
  { field: "working_capital", label: "Working Capital", group: "Balance Sheet", kind: "money", aliases: ["net working capital"] },
  { field: "current_ratio", label: "Current Ratio", group: "Balance Sheet", kind: "multiple" },
  { field: "quick_ratio", label: "Quick Ratio", group: "Balance Sheet", kind: "multiple" },
  { field: "debt_to_equity", label: "Debt / Equity", group: "Balance Sheet", kind: "multiple" },
  { field: "debt_to_assets", label: "Debt / Assets", group: "Balance Sheet", kind: "multiple" },
  { field: "debt_to_fcf", label: "Debt / FCF", group: "Balance Sheet", kind: "multiple" },
  { field: "net_debt_to_equity", label: "Net Debt / Equity", group: "Balance Sheet", kind: "multiple" },
  { field: "net_debt_to_ebitda", label: "Net Debt / EBITDA", group: "Balance Sheet", kind: "multiple" },
  { field: "net_debt_to_fcf", label: "Net Debt / FCF", group: "Balance Sheet", kind: "multiple" },
  { field: "interest_coverage", label: "Interest Coverage", group: "Balance Sheet", kind: "multiple" },

  { field: "roce", label: "Return on Capital", group: "Returns", kind: "percent", aliases: ["ROC", "return on capital employed"] },
  { field: "roic", label: "Return on Invested Capital / ROIC", group: "Returns", kind: "percent" },
  { field: "roe", label: "Return on Equity", group: "Returns", kind: "percent" },
  { field: "roa", label: "Return on Assets", group: "Returns", kind: "percent" },
  { field: "asset_turnover", label: "Asset Turnover", group: "Returns", kind: "multiple" },

  { field: "dividend_yield", label: "Dividend Yield", group: "Dividends & Buybacks", kind: "percent" },
  { field: "dividend_per_share", label: "Dividend Per Share", group: "Dividends & Buybacks", kind: "money" },
  { field: "payout_ratio", label: "Payout Ratio", group: "Dividends & Buybacks", kind: "percent" },
  { field: "shareholder_yield", label: "Shareholder Yield", group: "Dividends & Buybacks", kind: "percent", aliases: ["buyback yield"] },
];

export const SCREENER_METRIC_BY_FIELD = new Map(
  SCREENER_METRICS.map((metric) => [metric.field, metric]),
);

export const SCREENER_METRIC_GROUPS = Array.from(
  new Set(SCREENER_METRICS.map((metric) => metric.group)),
);

export const PERCENT_METRIC_FIELDS = new Set(
  SCREENER_METRICS.filter((metric) => metric.kind === "percent").map((metric) => metric.field),
);

export const MONEY_METRIC_FIELDS = new Set(
  SCREENER_METRICS.filter((metric) => metric.kind === "money").map((metric) => metric.field),
);

export const INTEGER_METRIC_FIELDS = new Set(
  SCREENER_METRICS.filter((metric) => metric.kind === "count").map((metric) => metric.field),
);

export function searchScreenerMetrics(query: string): ScreenerMetric[] {
  const normalized = query.trim().toLowerCase();
  if (!normalized) return SCREENER_METRICS;
  const tokens = normalized.split(/\s+/).filter(Boolean);
  return SCREENER_METRICS.filter((metric) => {
    const haystack = [
      metric.label,
      metric.field.replace(/_/g, " "),
      metric.group,
      ...(metric.aliases ?? []),
    ]
      .join(" ")
      .toLowerCase();
    return tokens.every((token) => haystack.includes(token));
  });
}
