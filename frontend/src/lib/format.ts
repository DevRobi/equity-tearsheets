/**
 * Display formatters.  Keep all number/percent/ratio formatting in one place
 * so the whole app has a consistent numerical style.
 */

const NBSP = "\u00A0";

/**
 * Parse a money/number input that may use K/M/B/T shorthand: "500M" \u2192 5e8,
 * "2.5b" \u2192 2.5e9, "1T" \u2192 1e12, "10k" \u2192 1e4. Commas/$/spaces are ignored.
 * Returns null for empty/invalid input.
 */
export function parseAbbrevNumber(raw: string): number | null {
  const s = String(raw).trim().replace(/[,$\s_]/g, "");
  if (!s) return null;
  const m = /^(-?\d*\.?\d+)([kmbt])?$/i.exec(s);
  if (!m) return null;
  const base = parseFloat(m[1]);
  if (!Number.isFinite(base)) return null;
  const mult =
    { k: 1e3, m: 1e6, b: 1e9, t: 1e12 }[(m[2] || "").toLowerCase() as "k" | "m" | "b" | "t"] ?? 1;
  return base * mult;
}

/** Compact a number back into K/M/B/T shorthand for display in an input. */
export function abbrevNumber(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "";
  const abs = Math.abs(n);
  const trim = (v: number) => v.toFixed(2).replace(/\.?0+$/, "");
  if (abs >= 1e12) return `${trim(n / 1e12)}T`;
  if (abs >= 1e9) return `${trim(n / 1e9)}B`;
  if (abs >= 1e6) return `${trim(n / 1e6)}M`;
  if (abs >= 1e3) return `${trim(n / 1e3)}K`;
  return String(n);
}

export function fmtDash(v: number | null | undefined): string {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : "";
}

function scale(v: number): { v: number; suffix: string } {
  const abs = Math.abs(v);
  if (abs >= 1e12) return { v: v / 1e12, suffix: "T" };
  if (abs >= 1e9) return { v: v / 1e9, suffix: "B" };
  if (abs >= 1e6) return { v: v / 1e6, suffix: "M" };
  if (abs >= 1e3) return { v: v / 1e3, suffix: "K" };
  return { v, suffix: "" };
}

export function fmtMoney(v: number | null | undefined, digits = 2): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const { v: sv, suffix } = scale(v!);
  if (!suffix) return `$${sv.toFixed(digits)}`;
  return `$${sv.toFixed(Math.abs(sv) >= 100 ? 1 : digits)}${suffix}`;
}

export function fmtMoneyFull(v: number | null | undefined, digits = 2): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  return v!.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: digits,
  });
}

export function fmtMoneyBillionsOrMillions(
  v: number | null | undefined,
  digits = 2,
): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const abs = Math.abs(v!);
  const divisor = abs >= 1e9 ? 1e9 : 1e6;
  const suffix = abs >= 1e9 ? "B" : "M";
  return `$${(v! / divisor).toFixed(digits)}${suffix}`;
}

export function fmtPercent(v: number | null | undefined, digits = 1): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  return `${(v! * 100).toFixed(digits)}%`;
}

export function fmtMultiple(v: number | null | undefined, digits = 1): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  return `${v!.toFixed(digits)}×`;
}

export function fmtNumber(v: number | null | undefined, digits = 2): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  return v!.toLocaleString("en-US", { maximumFractionDigits: digits });
}

export function fmtShares(v: number | null | undefined): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const { v: sv, suffix } = scale(v!);
  if (!suffix) return sv.toFixed(0);
  return `${sv.toFixed(2)}${suffix}`;
}

export function fmtDelta(v: number | null | undefined): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const sign = v! >= 0 ? "+" : "";
  return `${sign}${v!.toFixed(2)}`;
}

export function fmtDeltaPct(v: number | null | undefined): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const sign = v! >= 0 ? "+" : "";
  return `${sign}${v!.toFixed(2)}%`;
}

export function fmtDate(d: string | null | undefined): string {
  if (!d) return "—";
  try {
    return new Date(d).toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  } catch {
    return d;
  }
}

export function fmtYoY(v: number | null | undefined): string {
  const dash = fmtDash(v);
  if (dash) return dash;
  const sign = v! >= 0 ? "+" : "";
  return `${sign}${(v! * 100).toFixed(1)}%`;
}

/** CAGR for a specific horizon (`revenue_3y`, etc.). */
export function fmtCagrAt(
  g: Record<string, unknown>,
  base: string,
  years: 1 | 3 | 5,
): string {
  return fmtYoY(g[`${base}_${years}y`] as number | undefined);
}

/** Single 3y CAGR label from API fields `base_3y`. */
export function fmtCagr3(g: Record<string, unknown>, base: string): string {
  return fmtCagrAt(g, base, 3);
}

/** Five slot string of 1y–5y CAGR values from API fields `base_1y` … `base_5y`. */
export function fmtCagr15(g: Record<string, unknown>, base: string): string {
  return [1, 2, 3, 4, 5]
    .map((n) => fmtYoY(g[`${base}_${n}y`] as number | undefined))
    .join(" / ");
}
export { NBSP };
