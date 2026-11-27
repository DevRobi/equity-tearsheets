import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  Bell,
  Calculator,
  Columns3,
  FileText,
  LineChart,
  Table2,
} from "lucide-react";
import { Reveal, RevealStagger, RevealItem } from "@/components/Reveal";
import { OverviewSearchCta } from "@/components/OverviewSearchCta";
import { OverviewAuthButton } from "@/components/OverviewAuthButton";

const METRICS = [
  { value: "10K+", label: "Tickers indexed" },
  { value: "20y", label: "Historical facts" },
  { value: "80+", label: "Selectable metrics" },
  { value: "<1s", label: "Cached equity sheets" },
];

const DATA_SURFACES = [
  {
    href: "/compare",
    icon: Columns3,
    title: "Compare",
    body: "Put multiple tickers side by side across valuation, returns, margins, balance sheet, quote, and TTM fields.",
  },
  {
    href: "/screener",
    icon: Table2,
    title: "Screener",
    body: "Filter a ticker universe by numeric thresholds such as P/E, P/FCF, ROIC, FCF yield, market cap, and leverage.",
  },
  {
    href: "/alerts",
    icon: Bell,
    title: "Alerts",
    body: "Track rules such as price above a level or P/E below a threshold using live equity-sheet values.",
  },
];

const TEARSHEET_EXAMPLES = [
  {
    icon: BarChart3,
    label: "Valuation",
    title: "What am I paying?",
    body: "P/E, P/FCF, P/B, EV/EBITDA, FCF yield, earnings yield, market cap, and enterprise value.",
  },
  {
    icon: LineChart,
    label: "Growth",
    title: "Is the business growing?",
    body: "Revenue, EPS, and free-cash-flow growth over 1, 3, and 5 years, plus the annual history behind them.",
  },
  {
    icon: Table2,
    label: "Economics",
    title: "How profitable is it?",
    body: "Gross, EBITDA, EBIT, net, and FCF margins next to ROIC, ROE, ROA, ROCE, and asset turnover.",
  },
  {
    icon: FileText,
    label: "Statements",
    title: "What changed in the statements?",
    body: "TTM revenue, gross profit, operating income, net income, CFO, capex, FCF, SBC, and diluted shares.",
  },
  {
    icon: Calculator,
    label: "Balance sheet",
    title: "How is it financed?",
    body: "Cash, debt, net cash, current assets, total liabilities, debt/equity, current ratio, and NCAV/market cap.",
  },
];

const PREVIEW_ROWS = [
  { label: "Revenue TTM", value: "$130.5B" },
  { label: "FCF TTM", value: "$60.9B" },
  { label: "ROIC", value: "54.0%" },
  { label: "Debt / Equity", value: "0.18x" },
];

const CHART_BARS = [32, 46, 42, 59, 53, 67, 72, 69, 84, 91, 87, 96];

export default function Home() {
  return (
    <div className="-mx-6 -mb-24 -mt-10 overflow-hidden bg-[#f6f6f2] text-[#141411]">
      <section className="relative overflow-hidden border-b border-white/10 bg-[#050505] text-white">
        <div className="pointer-events-none absolute inset-0 opacity-[0.22] [background-image:linear-gradient(rgba(255,255,255,0.08)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.08)_1px,transparent_1px)] [background-size:72px_72px]" />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-[#050505] to-transparent" />

        <div className="relative mx-auto grid max-w-[1400px] gap-12 px-6 pb-16 pt-14 lg:grid-cols-[minmax(0,1fr)_minmax(420px,520px)] lg:items-end lg:pb-20 lg:pt-20">
          <div>
            <Reveal delay={0.08}>
              <h1 className="mt-7 max-w-4xl text-5xl font-medium leading-[0.98] tracking-normal text-white sm:text-6xl md:text-7xl lg:text-8xl">
                DevenIQ
              </h1>
            </Reveal>

            <Reveal delay={0.16}>
              <p className="mt-7 max-w-2xl text-base leading-8 text-white/68 md:text-lg">
                Investment research software covering fundamental financial data and ratios
                required for intelligent investing condensed into one single page per ticker to
                enable quick decision making and idea generation. One page: all that matters.
              </p>
            </Reveal>

            <Reveal delay={0.24}>
              <div className="mt-9 flex flex-wrap items-center gap-3">
                <OverviewSearchCta />
                <OverviewAuthButton />
              </div>
            </Reveal>
          </div>

          <Reveal delay={0.18}>
            <div className="relative">
              <div className="absolute -inset-4 border border-white/[0.03]" />
              <div className="relative overflow-hidden rounded-lg border border-white/12 bg-[#f7f6f0] text-[#151511] shadow-[0_32px_90px_rgba(0,0,0,0.45)]">
                <div className="flex items-start justify-between gap-5 border-b border-[#dedbd0] px-5 py-4">
                  <div>
                    <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6f6b5e]">
                      Equity sheet preview
                    </div>
                    <div className="mt-2 flex items-baseline gap-3">
                      <div className="text-3xl font-semibold leading-none tracking-normal">TICKER</div>
                      <div className="text-sm text-[#746f61]">Fundamental data view</div>
                    </div>
                  </div>
                  <div className="rounded-full border border-[#cfcabd] bg-white px-3 py-1 font-mono text-[10px] uppercase tracking-[0.14em] text-[#5c574b]">
                    Numeric
                  </div>
                </div>

                <div className="grid grid-cols-3 border-b border-[#dedbd0]">
                  {[
                    { k: "Price", v: "$211.14" },
                    { k: "P/E", v: "26.0x" },
                    { k: "P/FCF", v: "29.0x" },
                  ].map((item) => (
                    <div key={item.k} className="border-r border-[#dedbd0] px-5 py-4 last:border-r-0">
                      <div className="font-mono text-[10px] uppercase tracking-[0.13em] text-[#817b6a]">
                        {item.k}
                      </div>
                      <div className="mt-2 text-2xl font-medium tracking-normal text-[#141411]">
                        {item.v}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="grid lg:grid-cols-[1fr_178px]">
                  <div className="px-5 py-5">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#817b6a]">
                          Free cash flow
                        </div>
                        <div className="mt-1 text-sm text-[#5c574b]">Historical values</div>
                      </div>
                      <LineChart className="h-4 w-4 text-[#6f8f7a]" />
                    </div>
                    <div className="mt-6 flex h-36 items-end gap-2 border-b border-l border-[#d8d3c6] px-2">
                      {CHART_BARS.map((height, index) => (
                        <div key={`${height}-${index}`} className="flex h-full flex-1 items-end">
                          <div
                            className="w-full rounded-t-sm bg-[#1e4032]"
                            style={{
                              height: `${height}%`,
                              opacity: 0.34 + index * 0.045,
                            }}
                          />
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="border-t border-[#dedbd0] lg:border-l lg:border-t-0">
                    {PREVIEW_ROWS.map((row) => (
                      <div
                        key={row.label}
                        className="flex items-center justify-between gap-3 border-b border-[#dedbd0] px-4 py-3 last:border-b-0"
                      >
                        <span className="text-xs text-[#6a6458]">{row.label}</span>
                        <span className="font-mono text-xs text-[#141411]">{row.value}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="border-b border-[#dedbd2] bg-[#f6f6f2]">
        <div className="mx-auto grid max-w-[1400px] grid-cols-2 px-6 md:grid-cols-4">
          {METRICS.map((metric) => (
            <Reveal key={metric.label}>
              <div className="border-r border-[#dedbd2] py-8 pr-6 last:border-r-0 md:py-10">
                <div className="text-4xl font-medium leading-none tracking-normal text-[#141411] md:text-5xl">
                  {metric.value}
                </div>
                <div className="mt-3 font-mono text-[11px] uppercase tracking-[0.15em] text-[#777267]">
                  {metric.label}
                </div>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-[1400px] px-6 py-20 md:py-24">
        <div className="grid gap-10 lg:grid-cols-[0.72fr_1fr] lg:items-end">
          <Reveal>
            <div>
              <div className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-[#7a705d]">
                <BarChart3 className="h-3.5 w-3.5 text-[#a0843f]" />
                Data surfaces
              </div>
              <h2 className="mt-5 max-w-2xl text-4xl font-medium leading-[1.05] tracking-normal text-[#141411] md:text-6xl">
                Ratios, rows, alerts, and saved tables.
              </h2>
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <p className="max-w-2xl text-base leading-8 text-[#625f56]">
              The app displays hard numeric fields and formula-based ratios, keeping each table
              tied to core business and market numbers.
            </p>
          </Reveal>
        </div>

        <RevealStagger
          className="mt-12 grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4"
          stagger={0.04}
        >
          {DATA_SURFACES.map((surface) => {
            const Icon = surface.icon;
            return (
              <RevealItem key={surface.href}>
                <Link
                  href={surface.href}
                  className="group flex min-h-[230px] flex-col justify-between rounded-lg border border-[#dbd7cc] bg-white p-6 transition duration-300 ease-smooth hover:-translate-y-1 hover:border-[#b9ad8e] hover:shadow-[0_20px_50px_rgba(27,27,20,0.08)]"
                >
                  <div>
                    <div className="flex items-center justify-between gap-4">
                      <Icon className="h-5 w-5 text-[#7a705d]" />
                      <ArrowRight className="h-4 w-4 text-[#aaa18d] transition duration-300 ease-smooth group-hover:translate-x-0.5 group-hover:text-[#141411]" />
                    </div>
                    <h3 className="mt-8 text-3xl font-medium leading-none tracking-normal text-[#141411]">
                      {surface.title}
                    </h3>
                  </div>
                  <p className="mt-8 text-sm leading-7 text-[#656158]">{surface.body}</p>
                </Link>
              </RevealItem>
            );
          })}
        </RevealStagger>
      </section>

      <section className="bg-[#0d0d0b] text-white">
        <div className="mx-auto max-w-[1400px] px-6 py-20 md:py-24">
          <div className="grid gap-10 lg:grid-cols-[0.8fr_1fr] lg:items-end">
            <Reveal>
              <div>
                <div className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-white/46">
                  <FileText className="h-3.5 w-3.5 text-[#d7c27a]" />
                  Equity sheet examples
                </div>
                <h2 className="mt-5 max-w-2xl text-4xl font-medium leading-[1.05] tracking-normal md:text-6xl">
                  The questions an equity sheet should answer fast.
                </h2>
              </div>
            </Reveal>
            <Reveal delay={0.08}>
              <p className="max-w-2xl text-base leading-8 text-white/62">
                Pull up a ticker and scan the numbers that matter before deciding whether it
                deserves deeper work.
              </p>
            </Reveal>
          </div>

          <RevealStagger
            className="mt-12 grid overflow-hidden rounded-lg border border-white/10 bg-white/10 md:grid-cols-2 xl:grid-cols-5"
            stagger={0.06}
          >
            {TEARSHEET_EXAMPLES.map((step) => {
              const Icon = step.icon;
              return (
                <RevealItem key={step.label}>
                  <div className="h-full bg-[#0d0d0b] p-6">
                    <div className="flex items-center justify-between gap-4">
                      <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/12 bg-white/[0.04]">
                        <Icon className="h-4 w-4 text-[#d7c27a]" />
                      </div>
                      <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-white/34">
                        {step.label}
                      </div>
                    </div>
                    <h3 className="mt-8 text-xl font-medium leading-snug tracking-normal text-white">
                      {step.title}
                    </h3>
                    <p className="mt-4 text-sm leading-7 text-white/56">{step.body}</p>
                  </div>
                </RevealItem>
              );
            })}
          </RevealStagger>
        </div>
      </section>
    </div>
  );
}
