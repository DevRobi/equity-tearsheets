"use client";

import { Download } from "lucide-react";

function collectCss(): string {
  let css = "";
  for (const sheet of Array.from(document.styleSheets)) {
    try {
      for (const rule of Array.from(sheet.cssRules)) css += rule.cssText + "\n";
    } catch {
      // Cross-origin stylesheet — skip.
    }
  }
  return css;
}

/**
 * Exports the rendered tear sheet as a single self-contained HTML file:
 * all styles inlined, canvas charts rasterized to images, links absolutized.
 * The result opens in any browser — shareable with no app access needed.
 */
export function ExportSheetButton({ ticker }: { ticker: string }) {
  const onExport = () => {
    const root =
      document.querySelector(`[data-sheet-export-root="${ticker}"]`) ??
      document.querySelector("[data-sheet-export-root]");
    if (!root) return;

    const clone = root.cloneNode(true) as HTMLElement;
    // Drop UI chrome that makes no sense in a static file.
    clone.querySelectorAll("[data-no-export]").forEach((el) => el.remove());
    // cloneNode does not copy canvas bitmaps — replace with rendered images.
    const liveCanvases = root.querySelectorAll("canvas");
    clone.querySelectorAll("canvas").forEach((c, i) => {
      const live = liveCanvases[i] as HTMLCanvasElement | undefined;
      if (!live) return;
      try {
        const img = document.createElement("img");
        img.src = live.toDataURL("image/png");
        img.style.width = "100%";
        c.replaceWith(img);
      } catch {
        /* tainted canvas — leave as-is */
      }
    });
    // App-relative links would be dead in a file — point them at the app.
    clone.querySelectorAll("a").forEach((a) => {
      const href = a.getAttribute("href");
      if (href && href.startsWith("/")) {
        a.setAttribute("href", `${window.location.origin}${href}`);
      }
    });

    const today = new Date().toISOString().slice(0, 10);
    const html = [
      "<!DOCTYPE html>",
      `<html lang="en"><head><meta charset="utf-8" />`,
      `<meta name="viewport" content="width=device-width, initial-scale=1" />`,
      `<title>${ticker} — DevenIQ equity sheet (${today})</title>`,
      `<style>${collectCss()}</style>`,
      `</head><body class="${document.body.className}">`,
      `<main style="max-width:1280px;margin:0 auto;padding:24px;">${clone.outerHTML}</main>`,
      `</body></html>`,
    ].join("");

    const blob = new Blob([html], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${ticker}-sheet-${today}.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <button
      type="button"
      data-no-export
      onClick={onExport}
      title="Download this sheet as a standalone HTML file"
      className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-2 py-1 text-[10px] uppercase tracking-[0.14em] text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] hover:text-white"
    >
      <Download className="h-3 w-3" />
      Export
    </button>
  );
}
