#!/usr/bin/env python3
"""Record a frozen snapshot of API responses for the static demo build.

Drives the running app (frontend + FastAPI) with Playwright, intercepts every
``/api/...`` GET response, and also fetches a fixed list of endpoints directly
from the API so the snapshot is complete. Each body is saved under
``frontend/demo-data/`` with the same deterministic filename the browser-side
shim computes (``demoFileFor`` in ``src/lib/demo.ts``; keep the two in sync).

Usage (from ``frontend/``)::

    python scripts/record_demo.py --app http://localhost:3100 --api http://127.0.0.1:8100

Then build the demo with ``scripts/build_demo.sh``.

What is NOT recorded: per-user data (auth, account, watchlist, portfolio,
saved screens; the demo answers those with empty synthetic data) and any news
text (news fields/endpoints are saved as empty lists).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

DEFAULT_TICKERS = [
    "COST", "AAPL", "MSFT", "GOOGL", "BRK-B", "META",
    "V", "MA", "AMZN", "NVDA", "TSM", "KO",
]
PRICE_RANGES = ["1mo", "3mo", "6mo", "ytd", "1y", "5y", "10y", "max"]
# Saved strategies replayed on the screener page (US/SEC market, default filters).
# ``week_52_lows`` (~13 MB) and ``templeton`` (~22 MB) are left out for size.
DEFAULT_SCREENS = [
    "magic_formula", "buffett_moat", "lynch_gamp", "lynch_peg", "deep_value",
    "dividend_growth", "buffett_7x_ebit", "net_net", "pabrai_fcf_price",
    "spinoffs", "hedge_fund_ideas_q4_2025", "quality_compounder",
    "quality_below_200dma", "li_lu_compounder", "charlie_quality",
]

# Per-user endpoints: never recorded (the demo serves empty synthetic data).
EXCLUDED_PREFIXES = (
    "auth", "account", "watchlist", "screens", "portfolio", "following",
    "alerts", "profile", "screen-jobs",
)

# --------------------------------------------------------------------------- #
# Filename scheme: mirror of demoFileFor() in src/lib/demo.ts
# --------------------------------------------------------------------------- #
_SAFE = re.compile(r"^[A-Za-z0-9._-]$")
_MAX_NAME = 120


def _escape(s: str) -> str:
    out = []
    for ch in s:
        if _SAFE.match(ch):
            out.append(ch)
        else:
            out.extend(f"~{b:02X}" for b in ch.encode("utf-8"))
    return "".join(out)


def _fnv1a(s: str) -> str:
    h = 0x811C9DC5
    for b in s.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def demo_file_for(pathname: str, search: str = "") -> str:
    rel = re.sub(r"^/api/", "", pathname)
    segs = []
    for s in rel.split("/"):
        if not s:
            continue
        e = _escape(urllib.parse.unquote(s))
        if e in (".", ".."):
            e = e.replace(".", "~2E")
        segs.append(e)
    pairs = sorted(urllib.parse.parse_qsl(search.lstrip("?"), keep_blank_values=True))
    canonical_query = "&".join(f"{k}={v}" for k, v in pairs)
    last = segs.pop() if segs else "index"
    if canonical_query:
        last += "__" + _escape(canonical_query)
    if len(last) > _MAX_NAME:
        last = "h_" + _fnv1a("/".join(segs) + "/" + last)
    return "/".join(segs + [last]) + ".json"


# --------------------------------------------------------------------------- #
# Sanitising
# --------------------------------------------------------------------------- #
def _strip_news(obj):
    if isinstance(obj, dict):
        return {
            k: ([] if "news" in k.lower() else _strip_news(v)) for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_strip_news(v) for v in obj]
    return obj


_LOCAL_PATH = re.compile(r"^(?:/Users|/home|/private|[A-Za-z]:\\)[^\n]*$")


def _scrub_paths(obj):
    """Local absolute paths (e.g. ``manual_file``) -> repo-relative or bare name."""
    if isinstance(obj, str) and _LOCAL_PATH.match(obj):
        m = re.search(r"/(backend/.*|frontend/.*)$", obj)
        return m.group(1) if m else obj.replace("\\", "/").rsplit("/", 1)[-1]
    if isinstance(obj, dict):
        return {k: _scrub_paths(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub_paths(v) for v in obj]
    return obj


def _round_floats(obj, ndigits: int):
    if isinstance(obj, float):
        return round(obj, ndigits)
    if isinstance(obj, dict):
        return {k: _round_floats(v, ndigits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round_floats(v, ndigits) for v in obj]
    return obj


def _api_key(pathname: str) -> str:
    return re.sub(r"^/api/", "", pathname).strip("/")


def is_excluded(pathname: str) -> bool:
    key = _api_key(pathname)
    return key.split("/")[0] in EXCLUDED_PREFIXES


class Snapshot:
    def __init__(self, out: Path):
        self.out = out
        self.files: dict[str, int] = {}

    def save(self, pathname: str, search: str, body: bytes) -> str | None:
        if is_excluded(pathname):
            return None
        key = _api_key(pathname)
        rel = demo_file_for(pathname, search)
        is_stream = key == "screener/stream"
        if "news" in key.lower():
            text = "[]"
        elif is_stream:
            lines = []
            for line in body.decode("utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    lines.append(json.dumps(json.loads(line), separators=(",", ":")))
                except json.JSONDecodeError:
                    continue
            text = "\n".join(lines) + "\n"
        else:
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                return None
            data = _scrub_paths(_strip_news(data))
            if key.endswith("/prices"):
                data = _round_floats(data, 4)
            text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        dest = self.out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        self.files[rel] = len(text.encode("utf-8"))
        return rel


def fetch_direct(api: str, path_and_query: str, timeout: float = 120) -> bytes:
    req = urllib.request.Request(api.rstrip("/") + path_and_query, headers={"Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def record(args) -> int:
    from playwright.sync_api import sync_playwright

    out = Path(args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    snap = Snapshot(out)
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    failures: list[str] = []

    def direct(path_and_query: str, timeout: float = 120) -> bytes | None:
        u = urllib.parse.urlsplit(path_and_query)
        try:
            body = fetch_direct(args.api, path_and_query, timeout)
        except Exception as e:  # noqa: BLE001
            failures.append(f"{path_and_query}: {e}")
            return None
        snap.save(u.path, u.query, body)
        return body

    # 1. Direct endpoint list (server-rendered data the browser never fetches).
    names: dict[str, str] = {}
    for t in tickers:
        body = direct(f"/api/stock/{urllib.parse.quote(t)}", timeout=300)
        if body:
            names[t] = json.loads(body).get("company", {}).get("name") or t
        for p in PRICE_RANGES:
            direct(f"/api/stock/{urllib.parse.quote(t)}/prices?period={p}")
        print(f"  stock {t}: ok" if t in names else f"  stock {t}: FAILED", flush=True)
    direct("/api/screener/strategies")
    inv_body = direct("/api/superinvestors")
    investors = [i["slug"] for i in json.loads(inv_body)["investors"]] if inv_body else []
    for slug in investors:
        direct(f"/api/superinvestors/{urllib.parse.quote(slug)}")
    direct("/api/best-ideas", timeout=300)
    recorded_screens = []
    for slug in [s for s in args.screens.split(",") if s]:
        t0 = time.time()
        body = direct(
            f"/api/screener/stream?limit=12000&country=sec&strategy={slug}",
            timeout=args.screen_timeout,
        )
        if body and (b'"type": "done"' in body or b'"type":"done"' in body):
            recorded_screens.append(slug)
        print(f"  screen {slug}: {'ok' if slug in recorded_screens else 'skipped'} "
              f"({time.time() - t0:.1f}s)", flush=True)

    # 2. Click through the real UI and keep every /api/ GET it makes.
    def on_response(resp):
        try:
            req = resp.request
            u = urllib.parse.urlsplit(resp.url)
            if req.method != "GET" or not u.path.startswith("/api/") or resp.status != 200:
                return
            if _api_key(u.path) == "screener/stream":
                return  # recorded directly above
            body = resp.body()
        except Exception:  # noqa: BLE001
            return
        snap.save(u.path, u.query, body)

    app = args.app.rstrip("/")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        page.on("response", on_response)

        def visit(path: str, settle: float = 1.5):
            try:
                page.goto(app + path, wait_until="networkidle", timeout=120_000)
            except Exception as e:  # noqa: BLE001
                failures.append(f"visit {path}: {e}")
            page.wait_for_timeout(int(settle * 1000))

        visit("/")
        for t in tickers:
            visit(f"/stock/{t}")
        visit("/best-ideas")
        for label in ["Positions", "By stock", "Moves", "Stocks"]:
            try:
                page.get_by_role("button", name=re.compile(label, re.I)).first.click(timeout=2000)
                page.wait_for_timeout(800)
            except Exception:  # noqa: BLE001
                pass
        visit("/superinvestors")
        for slug in investors:
            visit(f"/superinvestors?investor={urllib.parse.quote(slug)}", settle=2.5)
        visit("/screener")
        visit("/compare", settle=4)
        browser.close()

    manifest = {
        "recorded_at": args.date,
        "tickers": [{"ticker": t, "name": names[t]} for t in tickers if t in names],
        "screens": recorded_screens,
        "investors": investors,
        "note": "Frozen API responses for the static demo; see scripts/record_demo.py.",
    }
    (out / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    total = sum(snap.files.values())
    print(f"\nSaved {len(snap.files)} files, {total / 1e6:.1f} MB -> {out}")
    if failures:
        print("Failures:", *failures, sep="\n  ")
    return 0


def main() -> int:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", default="http://localhost:3100", help="running frontend")
    ap.add_argument("--api", default="http://127.0.0.1:8100", help="running FastAPI backend")
    ap.add_argument("--out", default=str(here / "demo-data"))
    ap.add_argument("--tickers", default=",".join(DEFAULT_TICKERS))
    ap.add_argument("--screens", default=",".join(DEFAULT_SCREENS))
    ap.add_argument("--screen-timeout", type=float, default=60.0,
                    help="skip any screen stream slower than this (seconds)")
    ap.add_argument("--date", default=date.today().isoformat(), help="snapshot date shown in the banner")
    ap.add_argument("--self-test", action="store_true", help="print sample filenames and exit")
    args = ap.parse_args()
    if args.self_test:
        for p, q in [("/api/stock/COST", ""), ("/api/stock/BRK-B/prices", "period=5y"),
                     ("/api/screener", "country=sec&tickers=" + ",".join(DEFAULT_TICKERS * 4) + "&limit=12000")]:
            print(p, q[:40], "->", demo_file_for(p, q))
        return 0
    return record(args)


if __name__ == "__main__":
    sys.exit(main())
