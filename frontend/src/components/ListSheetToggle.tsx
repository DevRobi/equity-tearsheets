"use client";

import { BookOpen, List } from "lucide-react";
import { cn } from "@/lib/cn";

export type ListSheetMode = "list" | "sheet";

export function ListSheetToggle({
  mode,
  onChange,
}: {
  mode: ListSheetMode;
  onChange: (mode: ListSheetMode) => void;
}) {
  return (
    <div className="inline-flex rounded-lg border border-[var(--border)] bg-[var(--bg-elev-2)] p-1">
      <button
        type="button"
        onClick={() => onChange("list")}
        className={modeButtonClass(mode === "list")}
      >
        <List className="h-3.5 w-3.5" />
        List
      </button>
      <button
        type="button"
        onClick={() => onChange("sheet")}
        className={modeButtonClass(mode === "sheet")}
      >
        <BookOpen className="h-3.5 w-3.5" />
        Sheet
      </button>
    </div>
  );
}

function modeButtonClass(active: boolean) {
  return cn(
    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs transition-colors",
    active ? "bg-white text-black" : "text-white hover:bg-white/10",
  );
}
