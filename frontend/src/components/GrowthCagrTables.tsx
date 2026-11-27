import { cn } from "@/lib/cn";
import { fmtCagrAt } from "@/lib/format";

const HORIZONS = [1, 3, 5] as const;

const ROWS: { label: string; base: string }[] = [
  { label: "Revenue", base: "revenue" },
  { label: "EPS", base: "eps" },
  { label: "FCF", base: "fcf" },
  { label: "Dividend", base: "dividend" },
  { label: "Market cap", base: "market_cap" },
  { label: "Shares out.", base: "shares_out" },
  { label: "Total liabilities", base: "total_liabilities" },
];

export function GrowthCagrTables({
  growth,
  variant = "card",
}: {
  growth: Record<string, unknown>;
  variant?: "card" | "tearSheet";
}) {
  const embedded = variant === "tearSheet";
  return (
    <div
      className={
        embedded
          ? "group min-w-0 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-elev)] transition-colors duration-500 ease-smooth hover:border-[var(--border-strong)] hover:bg-[var(--bg-elev-2)]"
          : "card min-w-0 overflow-hidden"
      }
    >
      <div
        className={
          embedded
            ? "mono flex items-center justify-between border-b border-[var(--border)] px-2.5 py-1.5 text-[9px] uppercase tracking-[0.12em] text-[var(--text-fade)]"
            : "flex items-center justify-between border-b border-[var(--border)] px-3.5 py-2 font-[family-name:var(--font-mono)] text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]"
        }
      >
        <span>Growth (CAGR)</span>
      </div>
      <div className={embedded ? "min-w-0" : "overflow-x-auto"}>
        <table
          className={cn(
            "w-full border-collapse",
            embedded ? "min-w-0 text-[10px]" : "min-w-[260px] text-[12px]",
          )}
        >
          <thead>
            <tr className="border-b border-[var(--border)]">
              <th
                scope="col"
                className={cn(
                  "bg-[var(--bg-elev)] text-left font-normal text-[var(--text-fade)]",
                  embedded ? "w-[1%] px-2 py-1" : "px-3 py-2",
                )}
              />
              {HORIZONS.map((y) => (
                <th
                  key={y}
                  scope="col"
                  className={cn(
                    "mono bg-[var(--bg-elev)] text-right font-normal uppercase tracking-[0.12em] text-[var(--text-fade)]",
                    embedded
                      ? "px-1 py-1 text-[8px]"
                      : "px-2 py-2 text-[10px] tracking-[0.16em]",
                  )}
                >
                  {y}yr
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr
                key={row.base}
                className="border-b border-[var(--border)] last:border-b-0 hover:bg-white/[0.015]"
              >
                <th
                  scope="row"
                  className={cn(
                    "text-left font-normal text-[var(--text-dim)]",
                    embedded
                      ? "max-w-[6.25rem] px-2 py-[3px] text-[10px] leading-tight"
                      : "max-w-[9rem] px-3 py-[7px]",
                  )}
                >
                  {row.label}
                </th>
                {HORIZONS.map((y) => {
                  const v = fmtCagrAt(growth, row.base, y);
                  return (
                    <td
                      key={y}
                      className={cn(
                        "mono tnum text-right tabular-nums",
                        embedded
                          ? "px-1 py-[3px] text-[10px] leading-tight"
                          : "px-2 py-[7px]",
                        v === "—" ? "text-[var(--text-fade)]" : "text-white",
                      )}
                    >
                      {v}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
