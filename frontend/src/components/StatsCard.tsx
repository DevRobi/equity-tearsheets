import { cn } from "@/lib/cn";

export type StatsRow = { label: string; value: React.ReactNode; hint?: string };

export function StatsCard({
  title,
  rows,
  right,
  className,
  dense = false,
}: {
  title: string;
  rows: StatsRow[];
  right?: React.ReactNode;
  className?: string;
  /**
   * Tighter padding & smaller type for the Value-Line-style compact layout.
   * All data is preserved; only sizing shrinks.
   */
  dense?: boolean;
}) {
  return (
    <div className={cn("card", className)}>
      <div
        className={cn(
          "flex items-center justify-between border-b border-[var(--border)]",
          "font-[family-name:var(--font-mono)] uppercase text-[var(--text-dim)]",
          dense
            ? "px-3.5 py-2 text-[10px] tracking-[0.16em]"
            : "px-[18px] py-[14px] text-[11px] tracking-[0.16em]"
        )}
      >
        <span>{title}</span>
        {right}
      </div>
      <div>
        {rows.map((r) => (
          <div
            key={r.label}
            className={cn(
              "grid grid-cols-[1fr_auto] border-b border-[var(--border)] transition-colors duration-200",
              "last:border-b-0 hover:bg-white/[0.015]",
              dense ? "px-3.5 py-[7px] text-[12px]" : "px-[18px] py-[10px] text-[14px]"
            )}
          >
            <span className="text-[var(--text-dim)]" title={r.hint}>
              {r.label}
            </span>
            <span
              className={cn(
                "mono tnum text-white",
                dense ? "text-[12px]" : "text-[13px]"
              )}
            >
              {r.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
