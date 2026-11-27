import { fmtDate, fmtNumber, fmtPercent } from "@/lib/format";

export function CompanyBrief({ company }: { company: any }) {
  return (
    <div className="card">
      <div className="card-head">Company Brief</div>
      <div className="space-y-4 p-4 text-sm">
        {company.description && (
          <p className="leading-relaxed text-[var(--text-dim)]">{company.description}</p>
        )}
        <div className="grid grid-cols-2 gap-x-3 gap-y-3 md:grid-cols-4">
          {company.ceo && <Field label="CEO" value={company.ceo.replace(/\s+/g, " ")} />}
          {company.employees != null && (
            <Field label="Employees" value={fmtNumber(company.employees, 0)} />
          )}
          <Field label="IPO Date" value={fmtDate(company.ipo_date)} />
          <Field label="Country" value={company.country || "—"} />
          <Field label="Exchange" value={company.exchange || "—"} />
          <Field label="FY End" value={fmtFyEnd(company.fiscal_year_end)} />
          <Field label="SIC" value={company.sic_description || "—"} />
          <Field label="CIK" value={company.cik?.trim() ? company.cik : "—"} />
          {company.float_pct != null && (
            <Field label="Float" value={fmtPercent(company.float_pct)} />
          )}
          <Field
            label="Website"
            value={
              company.website ? (
                <a
                  href={company.website.startsWith("http") ? company.website : `https://${company.website}`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-white hover:underline"
                >
                  {company.website.replace(/^https?:\/\//, "").replace(/\/$/, "")}
                </a>
              ) : (
                "—"
              )
            }
          />
        </div>
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-widest text-[var(--text-fade)]">{label}</div>
      <div className="mt-0.5">{value}</div>
    </div>
  );
}

/** SEC gives fiscal_year_end as MMDD (e.g. "1127" → "Nov 27"). */
function fmtFyEnd(v: string | null | undefined): string {
  if (!v || v.length !== 4) return v || "—";
  const mm = parseInt(v.slice(0, 2), 10);
  const dd = parseInt(v.slice(2, 4), 10);
  const months = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
  ];
  if (!Number.isFinite(mm) || mm < 1 || mm > 12) return v;
  if (!Number.isFinite(dd) || dd < 1 || dd > 31) return v;
  return `${months[mm - 1]} ${dd}`;
}
