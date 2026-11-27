import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md py-20 text-center">
      <h1 className="text-2xl font-semibold">Ticker not found</h1>
      <p className="mt-2 text-[var(--text-dim)]">
        We look up tickers in the SEC EDGAR registry, which means US-listed filers only.
      </p>
      <Link
        href="/"
        className="mt-6 inline-block rounded-md border border-[var(--border)] bg-[var(--bg-elev)] px-4 py-2 text-sm hover:border-brand-500"
      >
        Back home
      </Link>
    </div>
  );
}
