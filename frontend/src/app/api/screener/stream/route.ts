import { NextRequest } from "next/server";

/** Server-side only — use loopback, not the browser's ``localhost``. */
const API_BASE = (
  process.env.API_BASE_URL ||
  process.env.NEXT_PUBLIC_API_BASE ||
  "http://127.0.0.1:8001"
).replace(/\/$/, "");

export const runtime = "nodejs";
// The static demo export (NEXT_DEMO=1) cannot proxy; the client answers the
// stream from the recorded snapshot instead (see components/DemoRuntime.tsx).
export const dynamic = process.env.NEXT_DEMO === "1" ? "force-static" : "force-dynamic";
export const maxDuration = 86400;

/**
 * Passthrough NDJSON stream to FastAPI. Forwards chunks explicitly so dev/proxy
 * does not buffer the full Korea universe before the browser sees bytes.
 */
export async function GET(request: NextRequest) {
  if (process.env.NEXT_DEMO === "1") {
    return new Response(JSON.stringify({ type: "error", detail: "Static demo: no backend" }), {
      status: 404,
      headers: { "Content-Type": "application/json" },
    });
  }
  const search = request.nextUrl.search;
  const target = `${API_BASE}/api/screener/stream${search}`;

  let upstream: Response;
  try {
    upstream = await fetch(target, { cache: "no-store" });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Backend unreachable";
    return new Response(
      JSON.stringify({ type: "error", detail: `Cannot reach API at ${API_BASE}: ${msg}` }),
      { status: 502, headers: { "Content-Type": "application/json" } },
    );
  }

  if (!upstream.ok) {
    const text = await upstream.text().catch(() => "");
    return new Response(text || upstream.statusText, {
      status: upstream.status,
      headers: { "Content-Type": upstream.headers.get("Content-Type") || "text/plain" },
    });
  }

  if (!upstream.body) {
    return new Response("Upstream stream has no body", { status: 502 });
  }

  const reader = upstream.body.getReader();
  const stream = new ReadableStream({
    async pull(controller) {
      const { done, value } = await reader.read();
      if (done) {
        controller.close();
        return;
      }
      controller.enqueue(value);
    },
    cancel() {
      void reader.cancel();
    },
  });

  return new Response(stream, {
    status: upstream.status,
    headers: {
      "Content-Type": "application/x-ndjson",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
