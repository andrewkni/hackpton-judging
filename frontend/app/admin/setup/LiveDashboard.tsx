import { useEffect, useState, type ReactNode } from "react";
import { api } from "../../../lib/api";
import { judgeStatus } from "../../judge/live-status";
import Readiness from "./Readiness";
import OrganizerJudgeView from "./OrganizerJudgeView";

type Batch = { id: string; assigned_at: string; resolved: number; size: number };
type Judge = {
  id: string; name: string; building: string | null; paused: boolean; checked_in: boolean; status: string;
  completed_batches: number; batch_limit: number; batch: Batch | null;
};
type Team = {
  id: string; name: string; building: string | null; table: number | null;
  status: string; availability: string; submitted: number; pending: number; points: number;
};
type Dashboard = { event_status: string; server_time: string; judges: Judge[]; teams: Team[] };
type BatchEntry = { id: string; judge_name: string; assigned_at: string; ended_at: string | null;
  state: "active" | "submitted" | "abandoned"; notes: string; organizer_entered: boolean };
const tabs = { summary: "Summary", judges: "Judges", teams: "Teams", log: "Batch log" } as const;
const batchState = { active: "In progress", submitted: "Submitted", abandoned: "Abandoned" };

const teamAvailability: Record<string, string> = {
  active: "Active", available: "Available", paused: "Paused", withdrawn: "Withdrawn", unassigned: "No table",
  complete: "Fully reviewed", absent_held: "Absent · held", reserved: "Reserved", at_capacity: "At capacity",
};

function elapsed(batch: Batch | null, time: number) {
  if (!batch || !time) return "—";
  const seconds = Math.max(0, Math.floor((time - Date.parse(batch.assigned_at)) / 1000));
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function Cell({ label, children }: { label?: string; children: ReactNode }) {
  return <td style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}
    className="block border-0 p-0! whitespace-normal wrap-anywhere lg:table-cell lg:border-t lg:px-2! lg:py-2!">
    {label && <span className="mr-2 text-xs font-semibold text-slate-600 lg:hidden">{label}</span>}{children}
  </td>;
}

export default function LiveDashboard({ base, eventStatus, onStarted }: {
  base: string; eventStatus: string; onStarted: () => void;
}) {
  const path = base + "/live";
  const [dashboard, setDashboard] = useState<Dashboard>();
  const [log, setLog] = useState<BatchEntry[]>();
  const [tab, setTab] = useState<keyof typeof tabs>("summary");
  const [query, setQuery] = useState("");
  const [oldestFirst, setOldestFirst] = useState(false);
  const [pending, setPending] = useState<string>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [clock, setClock] = useState(0);
  const [offset, setOffset] = useState(0);
  const [readinessRevision, setReadinessRevision] = useState(0);
  const [viewingJudge, setViewingJudge] = useState<Judge>();

  useEffect(() => {
    if (pending) return;
    let active = true;
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const [result, entries] = await Promise.all([
          api<Dashboard>(path + "/dashboard"),
          tab === "log" ? api<BatchEntry[]>(path + "/batch-log") : undefined,
        ]);
        if (!active) return;
        const now = Date.now();
        setOffset(Date.parse(result.server_time) - now);
        setClock(now);
        setDashboard(result);
        if (entries) setLog(entries);
        if (result.event_status === "live" && eventStatus === "setup") onStarted();
        setLoadError("");
      } catch (error) {
        if (active) setLoadError((error as Error).message);
      } finally {
        loading = false;
      }
    }
    void load();
    const interval = window.setInterval(load, 5000);
    return () => { active = false; window.clearInterval(interval); };
    // The callback updates the surrounding event selector. It does not affect polling.
  }, [path, pending, refresh, eventStatus, tab]);

  const ticking = !!dashboard?.judges.some(judge => judge.batch);
  useEffect(() => {
    if (!ticking) return;
    const interval = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(interval);
  }, [ticking]);

  async function update(key: string, endpoint: string, payload: object) {
    setPending(key);
    setError("");
    try {
      await api(path + endpoint, payload);
      if (key === "start") onStarted();
      if (eventStatus === "setup") setReadinessRevision(previous => previous + 1);
    } catch (error) {
      setError((error as Error).message);
      if (key === "start") setReadinessRevision(previous => previous + 1);
    } finally {
      setPending(undefined);
    }
  }

  const status = dashboard?.event_status ?? eventStatus;
  const canEdit = status !== "closed";
  const term = query.trim().toLowerCase();
  const judges = dashboard?.judges.filter(judge =>
    [judge.name, judge.building, judgeStatus[judge.status], judge.paused ? "Paused" : ""]
      .some(value => value?.toLowerCase().includes(term))
  ) ?? [];
  if (oldestFirst) {
    judges.sort((left, right) =>
      (left.batch ? Date.parse(left.batch.assigned_at) : Infinity) -
      (right.batch ? Date.parse(right.batch.assigned_at) : Infinity) || left.name.localeCompare(right.name)
    );
  }
  const teams = dashboard?.teams.filter(team =>
    [team.name, team.building, String(team.table ?? ""), teamAvailability[team.availability]]
      .some(value => value?.toLowerCase().includes(term))
  ) ?? [];
  const batches = log?.filter(entry => [entry.judge_name, entry.notes, batchState[entry.state]]
    .some(value => value.toLowerCase().includes(term)));
  const activeTeams = dashboard?.teams.filter(team => team.status === "active") ?? [];
  const submitted = activeTeams.reduce((sum, team) => sum + team.submitted, 0);
  const awaiting = activeTeams.reduce((sum, team) => sum + team.pending, 0);
  const totalReviews = activeTeams.length * 3;
  const reviewProgress = totalReviews ? Math.round(submitted / totalReviews * 100) : 0;
  const fullyReviewed = activeTeams.filter(team => team.submitted >= 3).length;
  const overallCompletion = activeTeams.length ? Math.round(fullyReviewed / activeTeams.length * 100) : 0;
  const buildingProgress = Array.from(activeTeams.reduce((groups, team) => {
    const name = team.building ?? "Unassigned";
    const group = groups.get(name) ?? { total: 0, completed: 0 };
    group.total += 1;
    if (team.submitted >= 3) group.completed += 1;
    groups.set(name, group);
    return groups;
  }, new Map<string, { total: number; completed: number }>()).entries())
    .map(([name, counts]) => ({ name, ...counts, percent: Math.round(counts.completed / counts.total * 100) }))
    .sort((left, right) => left.name.localeCompare(right.name));

  return <div className="grid gap-4">
    {status === "setup" && <Readiness key={readinessRevision} base={base} starting={!!pending}
      onStart={() => void update("start", "/start", {})}/>}
    <section className="grid gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2>{status === "setup" ? "Judging dashboard" : status === "closed" ? "Judging closed" : "Live judging"}</h2>
          {dashboard && status !== "setup" && <p>
            {submitted} / {totalReviews} reviews done · {reviewProgress}% estimated · {awaiting} pending · {fullyReviewed} fully reviewed
          </p>}
        </div>
        <button type="button" onClick={() => setRefresh(value => value + 1)} disabled={!!pending}>Refresh dashboard</button>
      </div>
      {dashboard && status !== "setup" && <div className="h-2.5 overflow-hidden rounded-full bg-slate-200" role="progressbar"
        aria-label="Estimated review progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={reviewProgress}>
        <div className="h-full rounded-full bg-orange-500 transition-[width]" style={{ width: `${reviewProgress}%` }}/>
      </div>}
      {(error || loadError) && <p role="alert" className="text-red-800!">{error || loadError}</p>}
      {!dashboard && !loadError && <p role="status">Loading dashboard…</p>}
      {dashboard && <>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-1" aria-label="Dashboard view">
            {(Object.keys(tabs) as (keyof typeof tabs)[]).map(item => <button key={item} type="button"
              onClick={() => { setTab(item); setQuery(""); }} aria-pressed={tab === item}
              className={tab === item ? "primary" : ""}>{tabs[item]}</button>)}
          </div>
          {tab !== "summary" && <input className="min-w-0 grow" type="search" placeholder={`Search ${tabs[tab].toLowerCase()}`}
            aria-label={`Search ${tabs[tab].toLowerCase()}`} value={query} onChange={event => setQuery(event.target.value)}/>}
          {tab === "judges" && <button type="button" aria-pressed={oldestFirst} onClick={() => setOldestFirst(value => !value)}>
            Longest on batch
          </button>}
        </div>
        {tab === "judges" && <table className="block w-full lg:table lg:table-fixed" aria-label="Judge activity">
          <colgroup className="hidden lg:table-column-group">
            {["17%", "11%", "15%", "9%", "13%", "13%", "22%"].map((width, index) =>
              <col key={index} style={{ width }}/>) }
          </colgroup>
          <thead className="hidden lg:table-header-group"><tr>
            {["Judge", "Building", "Status", "Batches", "Current batch", "Time on batch", "Actions"].map(label =>
              <th key={label} scope="col" className="px-2! py-2! whitespace-normal!">{label}</th>)}
          </tr></thead>
          <tbody className="grid gap-2 lg:table-row-group">
            {judges.map(judge => <tr key={judge.id} className="grid gap-1 rounded-lg border border-slate-200 p-3 lg:table-row lg:border-0 lg:p-0">
              <Cell><strong>{judge.name}</strong></Cell>
              <Cell label="Building">{judge.building ?? "Unassigned"}</Cell>
              <Cell label="Status">
                {status === "setup" ? judge.paused ? "Paused" : judge.checked_in ? "Checked in" : "Not checked in" : judgeStatus[judge.status]}
                {judge.batch && judge.paused && " · Paused after batch"}
              </Cell>
              <Cell label="Batches">{judge.completed_batches} / {judge.batch_limit}</Cell>
              <Cell label="Current batch">{judge.batch ? `${judge.batch.resolved} / ${judge.batch.size} resolved` : "—"}</Cell>
              <Cell label="Time on batch"><span className="font-mono tabular-nums">{elapsed(judge.batch, clock + offset)}</span></Cell>
              <Cell>
                {canEdit && <div className="flex flex-wrap gap-1">
                  <button type="button" disabled={!!pending} aria-label={`${judge.paused ? "Resume" : "Pause"} ${judge.name}`}
                    onClick={() => void update(judge.id, "/judges/" + judge.id + "/pause", { paused: !judge.paused })}>
                    {judge.paused ? "Resume" : "Pause"}
                  </button>
                  {status === "live" && judge.batch && <button type="button" disabled={!!pending}
                    className="border-red-300! text-red-800 hover:bg-red-50"
                    aria-label={`Abandon batch for ${judge.name}`}
                    onClick={() => {
                      if (judge.batch && window.confirm(`Abandon the batch for ${judge.name} and pause this judge? Pending reviews from this batch will be discarded.`)) {
                        void update(judge.id, "/judges/" + judge.id + "/abandon", { batch_id: judge.batch.id });
                      }
                    }}>Abandon batch</button>}
                  {status === "live" && <button type="button" disabled={!!pending}
                    onClick={() => setViewingJudge(judge)}>View as judge</button>}
                </div>}
              </Cell>
            </tr>)}
          </tbody>
        </table>}
        {tab === "teams" && <table className="block w-full lg:table lg:table-fixed" aria-label="Team activity">
          <colgroup className="hidden lg:table-column-group">
            {["27%", "12%", "7%", "11%", "8%", "12%", "7%", "16%"].map((width, index) =>
              <col key={index} style={{ width }}/>) }
          </colgroup>
          <thead className="hidden lg:table-header-group"><tr>
            {["Project", "Building", "Table", "Submitted", "Pending", "Availability", "Points", "Actions"].map(label =>
              <th key={label} scope="col" className="px-2! py-2! whitespace-normal!">{label}</th>)}
          </tr></thead>
          <tbody className="grid gap-2 lg:table-row-group">
            {teams.map(team => <tr key={team.id} className="grid gap-1 rounded-lg border border-slate-200 p-3 lg:table-row lg:border-0 lg:p-0">
              <Cell><strong className="block min-w-0" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>{team.name}</strong></Cell>
              <Cell label="Building">{team.building ?? "Unassigned"}</Cell>
              <Cell label="Table">{team.table ?? "—"}</Cell>
              <Cell label="Submitted">{team.submitted} / 3</Cell>
              <Cell label="Pending">{team.pending}</Cell>
              <Cell label="Availability">{teamAvailability[team.availability]}</Cell>
              <Cell label="Points">{team.points}</Cell>
              <Cell>{canEdit && team.status !== "withdrawn" && <button type="button" disabled={!!pending}
                aria-label={`${team.status === "paused" ? "Resume" : "Pause"} ${team.name}`}
                onClick={() => void update(team.id, "/teams/" + team.id + "/pause", { paused: team.status !== "paused" })}>
                {team.status === "paused" ? "Resume" : "Pause"}
              </button>}</Cell>
            </tr>)}
          </tbody>
        </table>}
        {tab === "summary" && <div className="grid gap-3 lg:grid-cols-[minmax(250px,0.8fr)_minmax(0,1.2fr)]">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <h3 className="font-semibold">Fully reviewed teams</h3>
            <p className="mt-2 flex items-baseline gap-2">
              <strong className="text-3xl text-slate-900">{fullyReviewed}</strong>
              <span>of {activeTeams.length} active teams · {overallCompletion}%</span>
            </p>
            <div className="mt-3 h-3 overflow-hidden rounded-full bg-slate-200" role="progressbar"
              aria-label="Overall team completion" aria-valuemin={0} aria-valuemax={100} aria-valuenow={overallCompletion}>
              <div className="h-full rounded-full bg-orange-500 transition-[width]" style={{ width: `${overallCompletion}%` }}/>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <h3 className="font-semibold">Completed teams by building</h3>
            {!buildingProgress.length ? <p className="mt-2">No active teams to summarize.</p> :
              <ul className="mt-3 grid gap-4">
                {buildingProgress.map(building => <li key={building.name}>
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <strong>{building.name}</strong>
                    <span className="text-sm text-slate-600">{building.completed} / {building.total} · {building.percent}%</span>
                  </div>
                  <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-200" role="progressbar"
                    aria-label={`${building.name} team completion`} aria-valuemin={0} aria-valuemax={100}
                    aria-valuenow={building.percent}>
                    <div className="h-full rounded-full bg-orange-500 transition-[width]" style={{ width: `${building.percent}%` }}/>
                  </div>
                </li>)}
              </ul>}
          </div>
        </div>}
        {tab === "log" && <>
          {!batches && !loadError && <p role="status">Loading batch log…</p>}
          {batches && !batches.length && <p>No batches to show.</p>}
          {!!batches?.length && <ul aria-label="Batch log" className="grid gap-2">
            {batches.map(entry => <li key={entry.id} className="rounded-lg border border-slate-200 p-3">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <strong>{entry.judge_name}</strong>
                <span className="text-sm text-slate-600">{batchState[entry.state]}{entry.organizer_entered ? " · Organizer assisted" : ""} · <time dateTime={entry.assigned_at}>
                  {new Date(entry.assigned_at).toLocaleString()}
                </time></span>
              </div>
              <p className="mt-1 whitespace-pre-wrap wrap-anywhere">{entry.notes.trim() || "No notes"}</p>
            </li>)}
          </ul>}
        </>}
        {((tab === "judges" && !judges.length) || (tab === "teams" && !teams.length)) && <p>No {tab} to show.</p>}
      </>}
    </section>
    {viewingJudge && <OrganizerJudgeView key={viewingJudge.id} base={base} judgeId={viewingJudge.id}
      judgeName={viewingJudge.name} onClose={() => setViewingJudge(undefined)}
      onUpdated={() => setRefresh(value => value + 1)}/>}
  </div>;
}
