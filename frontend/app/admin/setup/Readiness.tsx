import { pollWhileVisible } from "../../../lib/polling";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type Named } from "../../../lib/api";

const sections = {
  venues: { label: "Venues & tables", path: "/admin/setup/venues" },
  judges: { label: "Judges & check-in", path: "/admin/setup/judges" },
  teams: { label: "Teams & Devpost", path: "/admin/setup/teams" },
  practice: { label: "Practice round", path: "/admin/setup/practice" },
};

type Issue = { code: string; section: keyof typeof sections; message: string; building_id: string | null };
type Building = Named & {
  active_teams: number;
  checked_in_judges: number;
  available_review_slots: number;
  required_reviews: number;
};
type Report = {
  event_status: "setup" | "live" | "closed";
  ready: boolean;
  mapped_tables: number;
  active_teams: number;
  placed_teams: number;
  checked_in_judges: number;
  staffed_judges: number;
  assigned_judges: number;
  judges_with_usable_codes: number;
  practice_open: boolean;
  practice_submissions: number;
  buildings: Building[];
  blockers: Issue[];
  warnings: Issue[];
};

function IssueList({ title, issues, warning = false }: { title: string; issues: Issue[]; warning?: boolean }) {
  if (!issues.length) return null;
  return (
    <div className={`rounded-lg border p-3 ${warning ? "border-amber-200 bg-amber-50" : "border-red-200 bg-red-50"}`}>
      <h3 className={`mb-2 font-semibold ${warning ? "text-amber-950" : "text-red-950"}`}>{title}</h3>
      <ul className="grid gap-2 text-sm">
        {issues.map((issue) => (
          <li
            key={`${issue.code}-${issue.building_id ?? ""}`}
            className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1"
          >
            <span>{issue.message}</span>
            <Link
              href={sections[issue.section].path}
              scroll={false}
              className="rounded font-semibold underline underline-offset-2"
            >
              {sections[issue.section].label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Readiness({
  base,
  onStart,
  starting,
}: {
  base: string;
  onStart: () => void;
  starting: boolean;
}) {
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [request, setRequest] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const stop = pollWhileVisible(
      () =>
        api<Report>(base + "/readiness")
          .then((data) => {
            if (active) {
              setReport(data);
              setError("");
            }
          })
          .catch((err) => {
            if (active) setError(err.message);
          })
          .finally(() => {
            if (active) setLoading(false);
          }),
      5000,
    );
    return () => {
      active = false;
      stop();
    };
  }, [base, request]);

  function refresh() {
    setLoading(true);
    setError("");
    setRequest((previous) => previous + 1);
  }

  const status =
    report?.event_status === "live"
      ? "Judging is live"
      : report?.event_status === "closed"
        ? "Judging is closed"
        : report?.ready
          ? report.warnings.length
            ? "Ready with warnings"
            : "Ready for live judging"
          : "Needs attention";
  const statusColor =
    report?.event_status !== "setup"
      ? "bg-slate-100 text-slate-800!"
      : report.ready && !report.warnings.length
        ? "bg-green-100 text-green-900!"
        : "bg-amber-100 text-amber-950!";
  const counts = report && [
    ["Mapped tables", report.mapped_tables],
    ["Active teams with tables", `${report.placed_teams} of ${report.active_teams}`],
    ["Checked-in judges with buildings", `${report.staffed_judges} of ${report.checked_in_judges}`],
    ["Assigned judges with usable codes", `${report.judges_with_usable_codes} of ${report.assigned_judges}`],
  ];

  return (
    <section className="grid gap-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2>Judging readiness</h2>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={loading || starting} onClick={refresh}>
            {error ? "Retry" : "Refresh"}
          </button>
          {report?.event_status === "setup" && (
            <button
              type="button"
              className="primary"
              disabled={loading || !!error || !report.ready || starting}
              onClick={onStart}
            >
              {starting ? "Starting…" : "Start live judging"}
            </button>
          )}
        </div>
      </div>
      {loading && <p role="status">Checking event readiness…</p>}
      {error && (
        <p role="alert" className="text-red-800!">
          {error}
        </p>
      )}
      {report && !loading && !error && (
        <>
          <p role="status" className={`w-fit rounded-md px-2.5 py-1 font-semibold ${statusColor}`}>
            {status}
          </p>
          {report.event_status === "setup" && counts && (
            <>
              <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                {counts.map(([label, value]) => (
                  <div key={label} className="rounded-lg border border-slate-200 px-3 py-2">
                    <dt className="text-sm text-slate-600">{label}</dt>
                    <dd className="text-lg font-semibold tabular-nums">{value}</dd>
                  </div>
                ))}
              </dl>
              <p>
                Practice {report.practice_open ? "open" : "closed"} · {report.practice_submissions} submitted
              </p>
              <IssueList title="Fix before judging" issues={report.blockers} />
              <IssueList title="Warnings" issues={report.warnings} warning />
              {!!report.buildings.length && (
                <div className="grid gap-2">
                  <h3 className="font-semibold">By building</h3>
                  <ul className="grid gap-2">
                    {report.buildings.map((building) => (
                      <li
                        key={building.id}
                        className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 rounded-lg border border-slate-200 px-3 py-2"
                      >
                        <strong className="wrap-anywhere text-sm">{building.name}</strong>
                        <p>
                          {building.active_teams} active teams · {building.checked_in_judges} checked-in judges
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
