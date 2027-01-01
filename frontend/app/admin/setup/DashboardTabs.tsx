import type { ReactNode } from "react";
import { judgeStatus } from "../../judge/live-status";
import {
  batchState,
  teamAvailability,
  type Judge,
  type Team,
  type BatchEntry,
  type summarizeDashboard,
} from "./dashboard";

function elapsed(batch: Judge["batch"], time: number) {
  if (!batch || !time) return "—";
  const seconds = Math.max(0, Math.floor((time - Date.parse(batch.assigned_at)) / 1000));
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function Cell({ label, children }: { label?: string; children: ReactNode }) {
  return (
    <td
      style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}
      className="block border-0 p-0! whitespace-normal wrap-anywhere lg:table-cell lg:border-t lg:px-2! lg:py-2!"
    >
      {label && <span className="mr-2 text-xs font-semibold text-slate-600 lg:hidden">{label}</span>}
      {children}
    </td>
  );
}

type ActivityProps = {
  canEdit: boolean;
  pending?: string;
  update: (key: string, endpoint: string, payload: object) => Promise<void>;
};

export function JudgeActivity({
  judges,
  status,
  now,
  canEdit,
  pending,
  update,
  onView,
}: ActivityProps & { judges: Judge[]; status: string; now: number; onView: (judge: Judge) => void }) {
  return (
    <table className="block w-full lg:table lg:table-fixed" aria-label="Judge activity">
      <colgroup className="hidden lg:table-column-group">
        {["17%", "11%", "15%", "9%", "13%", "13%", "22%"].map((width, index) => (
          <col key={index} style={{ width }} />
        ))}
      </colgroup>
      <thead className="hidden lg:table-header-group">
        <tr>
          {["Judge", "Building", "Status", "Batches", "Current batch", "Time on batch", "Actions"].map((label) => (
            <th key={label} scope="col" className="px-2! py-2! whitespace-normal!">
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="grid gap-2 lg:table-row-group">
        {judges.map((judge) => (
          <tr
            key={judge.id}
            className="grid gap-1 rounded-lg border border-slate-200 p-3 lg:table-row lg:border-0 lg:p-0"
          >
            <Cell>
              <strong>{judge.name}</strong>
            </Cell>
            <Cell label="Building">{judge.building ?? "Unassigned"}</Cell>
            <Cell label="Status">
              {status === "setup"
                ? judge.paused
                  ? "Paused"
                  : judge.checked_in
                    ? "Checked in"
                    : "Not checked in"
                : judgeStatus[judge.status]}
              {judge.batch && judge.paused && " · Paused after batch"}
            </Cell>
            <Cell label="Batches">
              {judge.completed_batches} / {judge.batch_limit}
            </Cell>
            <Cell label="Current batch">
              {judge.batch ? `${judge.batch.resolved} / ${judge.batch.size} resolved` : "—"}
            </Cell>
            <Cell label="Time on batch">
              <span className="font-mono tabular-nums">{canEdit ? elapsed(judge.batch, now) : "—"}</span>
            </Cell>
            <Cell>
              {canEdit && (
                <div className="flex flex-wrap gap-1">
                  <button
                    type="button"
                    disabled={!!pending}
                    aria-label={`${judge.paused ? "Resume" : "Pause"} ${judge.name}`}
                    onClick={() => void update(judge.id, "/judges/" + judge.id + "/pause", { paused: !judge.paused })}
                  >
                    {judge.paused ? "Resume" : "Pause"}
                  </button>
                  {status === "live" && judge.batch && (
                    <button
                      type="button"
                      disabled={!!pending}
                      className="border-red-300! text-red-800 hover:bg-red-50"
                      aria-label={`Abandon batch for ${judge.name}`}
                      onClick={() => {
                        if (
                          judge.batch &&
                          window.confirm(
                            `Abandon the batch for ${judge.name} and pause this judge? Pending reviews from this batch will be discarded.`,
                          )
                        ) {
                          void update(judge.id, "/judges/" + judge.id + "/abandon", {
                            batch_id: judge.batch.id,
                          });
                        }
                      }}
                    >
                      Abandon batch
                    </button>
                  )}
                  {status === "live" && (
                    <button type="button" disabled={!!pending} onClick={() => onView(judge)}>
                      View as judge
                    </button>
                  )}
                </div>
              )}
            </Cell>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function TeamActivity({
  teams,
  target,
  canEdit,
  pending,
  update,
}: ActivityProps & { teams: Team[]; target: number }) {
  return (
    <table className="block w-full lg:table lg:table-fixed" aria-label="Team activity">
      <colgroup className="hidden lg:table-column-group">
        {["27%", "12%", "7%", "11%", "8%", "12%", "7%", "16%"].map((width, index) => (
          <col key={index} style={{ width }} />
        ))}
      </colgroup>
      <thead className="hidden lg:table-header-group">
        <tr>
          {["Project", "Building", "Table", "Submitted", "Pending", "Availability", "Points", "Actions"].map(
            (label) => (
              <th key={label} scope="col" className="px-2! py-2! whitespace-normal!">
                {label}
              </th>
            ),
          )}
        </tr>
      </thead>
      <tbody className="grid gap-2 lg:table-row-group">
        {teams.map((team) => (
          <tr
            key={team.id}
            className="grid gap-1 rounded-lg border border-slate-200 p-3 lg:table-row lg:border-0 lg:p-0"
          >
            <Cell>
              <strong className="block min-w-0" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>
                {team.name}
              </strong>
              {team.absences > 0 && (
                <span className="mt-1 inline-block rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
                  {team.absences} {team.absences === 1 ? "absence" : "absences"}
                </span>
              )}
            </Cell>
            <Cell label="Building">{team.building ?? "Unassigned"}</Cell>
            <Cell label="Table">{team.table ?? "—"}</Cell>
            <Cell label="Submitted">
              {team.submitted} / {target}
            </Cell>
            <Cell label="Pending">{team.pending}</Cell>
            <Cell label="Availability">{teamAvailability[team.availability]}</Cell>
            <Cell label="Points">{team.points}</Cell>
            <Cell>
              {canEdit && team.status !== "withdrawn" && (
                <button
                  type="button"
                  disabled={!!pending}
                  aria-label={`${team.status === "paused" ? "Resume" : "Pause"} ${team.name}`}
                  onClick={() =>
                    void update(team.id, "/teams/" + team.id + "/pause", { paused: team.status !== "paused" })
                  }
                >
                  {team.status === "paused" ? "Resume" : "Pause"}
                </button>
              )}
            </Cell>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function DashboardSummary({
  fullyReviewed,
  activeTeamCount,
  overallCompletion,
  buildingProgress,
}: ReturnType<typeof summarizeDashboard>) {
  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(250px,0.8fr)_minmax(0,1.2fr)]">
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <h3 className="font-semibold">Fully reviewed teams</h3>
        <p className="mt-2 flex items-baseline gap-2">
          <strong className="text-3xl text-slate-900">{fullyReviewed}</strong>
          <span>
            of {activeTeamCount} active teams · {overallCompletion}%
          </span>
        </p>
        <div
          className="mt-3 h-3 overflow-hidden rounded-full bg-slate-200"
          role="progressbar"
          aria-label="Overall team completion"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={overallCompletion}
        >
          <div
            className="h-full rounded-full bg-orange-500 transition-[width]"
            style={{ width: `${overallCompletion}%` }}
          />
        </div>
      </div>
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <h3 className="font-semibold">Completed teams by building</h3>
        {!buildingProgress.length ? (
          <p className="mt-2">No active teams to summarize.</p>
        ) : (
          <ul className="mt-3 grid gap-4">
            {buildingProgress.map((building) => (
              <li key={building.name}>
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <strong>{building.name}</strong>
                  <span className="text-sm text-slate-600">
                    {building.completed} / {building.total} · {building.percent}%
                  </span>
                </div>
                <div
                  className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-200"
                  role="progressbar"
                  aria-label={`${building.name} team completion`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={building.percent}
                >
                  <div
                    className="h-full rounded-full bg-orange-500 transition-[width]"
                    style={{ width: `${building.percent}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export function BatchLog({
  batches,
  loadError,
  status,
  onView,
}: {
  batches: BatchEntry[] | undefined;
  loadError: string;
  status: string;
  onView: (id: string) => void;
}) {
  return (
    <>
      {!batches && !loadError && <p role="status">Loading batch log…</p>}
      {batches && !batches.length && <p>No batches to show.</p>}
      {!!batches?.length && (
        <ul aria-label="Batch log" className="grid gap-2">
          {batches.map((entry) => (
            <li key={entry.id} className="rounded-lg border border-slate-200 p-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <strong>
                  {entry.judge_name} · Batch #{entry.batch_number}
                </strong>
                {entry.edited && (
                  <span className="rounded-full bg-orange-100 px-2 py-1 text-xs font-semibold text-orange-900">
                    Edited
                  </span>
                )}
                <span className="text-sm text-slate-600">
                  {status === "closed" && entry.state === "active" ? "On hold" : batchState[entry.state]}
                  {entry.organizer_entered ? " · Organizer assisted" : ""} ·{" "}
                  <time dateTime={entry.assigned_at}>{new Date(entry.assigned_at).toLocaleString()}</time>
                </span>
              </div>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <p>Tables {entry.projects.map((project) => project.table ?? "—").join(", ")}</p>
                  <p className="whitespace-pre-wrap wrap-anywhere">{entry.notes.trim() || "No notes"}</p>
                </div>
                <button type="button" onClick={() => onView(entry.id)}>
                  View batch
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
