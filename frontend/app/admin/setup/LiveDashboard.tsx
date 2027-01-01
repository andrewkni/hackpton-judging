import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../../../lib/api";
import { judgeStatus } from "../../judge/live-status";
import { pollWhileVisible } from "../../../lib/polling";
import Readiness from "./Readiness";
import OrganizerJudgeView from "./OrganizerJudgeView";
import BatchDetails from "./BatchDetails";

import { filterDashboard, summarizeDashboard, type Dashboard, type BatchEntry, type Judge } from "./dashboard";
import { JudgeActivity, TeamActivity, DashboardSummary, BatchLog } from "./DashboardTabs";

const tabs = { summary: "Summary", judges: "Judges", teams: "Teams", log: "Batch log" } as const;

export default function LiveDashboard({
  base,
  eventName,
  eventStatus,
  onStatusChange,
}: {
  base: string;
  eventName: string;
  eventStatus: string;
  onStatusChange: (status: string) => void;
}) {
  const router = useRouter();
  const confirmation = useRef<HTMLDialogElement>(null);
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
  const [batchId, setBatchId] = useState<string>();
  const reportPolledStatus = useEffectEvent(onStatusChange);

  useEffect(() => {
    if (pending) return;
    let active = true;
    let loading = false;
    let poll = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const [result, entries] = await Promise.all([
          api<Dashboard>(path + (poll ? "/dashboard?poll=true" : "/dashboard")),
          tab === "log" ? api<BatchEntry[]>(path + "/batch-log") : undefined,
        ]);
        if (!active) return;
        const now = Date.now();
        setOffset(Date.parse(result.server_time) - now);
        setClock(now);
        poll = true;
        setDashboard(result);
        if (entries) setLog(entries);
        if (result.event_status !== eventStatus) {
          confirmation.current?.close();
          if (result.event_status === "closed") setViewingJudge(undefined);
          reportPolledStatus(result.event_status);
        }
        setLoadError("");
      } catch (error) {
        if (active) setLoadError((error as Error).message);
      } finally {
        loading = false;
      }
    }
    const stopPolling = pollWhileVisible(load, 5000);
    return () => {
      active = false;
      stopPolling();
    };
  }, [path, pending, refresh, eventStatus, tab]);

  const ticking = dashboard?.event_status === "live" && dashboard.judges.some((judge) => judge.batch);
  useEffect(() => {
    if (!ticking) return;
    return pollWhileVisible(() => setClock(Date.now()), 1000);
  }, [ticking]);

  async function update(key: string, endpoint: string, payload: object) {
    setPending(key);
    setError("");
    try {
      const result = await api<{ event_status?: string }>(path + endpoint, payload);
      if (result.event_status) {
        const next = result.event_status;
        setDashboard((previous) => previous && { ...previous, event_status: next });
        onStatusChange(next);
        if (next === "closed") router.push("/admin/setup/finalists", { scroll: false });
      }
      if (eventStatus === "setup") setReadinessRevision((previous) => previous + 1);
    } catch (error) {
      setError((error as Error).message);
      if (key === "start") setReadinessRevision((previous) => previous + 1);
    } finally {
      setPending(undefined);
    }
  }

  const status = dashboard?.event_status ?? eventStatus;
  const canEdit = status !== "closed";
  const { judges, teams, batches } = filterDashboard(dashboard, log, query, oldestFirst, judgeStatus);
  const summary = summarizeDashboard(dashboard);
  const { target, activeTeamCount, fullyReviewed, pendingReviews, progressLabel, reviewProgress, activeBatches } =
    summary;

  return (
    <div className="grid gap-4">
      {status === "setup" && (
        <Readiness
          key={readinessRevision}
          base={base}
          starting={!!pending}
          onStart={() => void update("start", "/start", {})}
        />
      )}
      <section className="grid gap-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2>
              {status === "setup" ? "Judging dashboard" : status === "closed" ? "Judging closed" : "Live judging"}
            </h2>
            {dashboard && status !== "setup" && (
              <p>
                {progressLabel} · {reviewProgress}% of target · {pendingReviews} pending · {fullyReviewed} fully
                reviewed
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setRefresh((value) => value + 1)} disabled={!!pending}>
              Refresh dashboard
            </button>
            {dashboard && status !== "setup" && (
              <button
                type="button"
                disabled={!!pending || !!loadError}
                className={canEdit ? "border-red-300! text-red-800 hover:bg-red-50" : ""}
                onClick={() => confirmation.current?.showModal()}
              >
                {canEdit ? "End judging" : "Reopen judging"}
              </button>
            )}
          </div>
        </div>
        <dialog ref={confirmation} aria-labelledby="judging-confirmation">
          <h2 id="judging-confirmation">
            {canEdit ? "End" : "Reopen"} judging for {eventName}?
          </h2>
          {canEdit ? (
            <>
              <ul className="my-4 grid gap-1 text-sm">
                <li>
                  {progressLabel} for active teams ({reviewProgress}% of target)
                </li>
                <li>
                  {fullyReviewed} fully reviewed · {activeTeamCount - fullyReviewed} incomplete
                </li>
                <li>
                  {activeBatches} {activeBatches === 1 ? "batch" : "batches"} in progress
                </li>
              </ul>
              <p>
                Only submitted reviews count toward finalist standings. Judges can resume unfinished batches if you
                reopen judging.
              </p>
            </>
          ) : (
            <p className="mt-3">
              Judges can resume saved batches and submit new reviews. Finalist standings can change again.
            </p>
          )}
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => confirmation.current?.close()}>
              Cancel
            </button>
            <button
              type="button"
              disabled={!!pending || !!loadError}
              className={canEdit ? "bg-red-700! border-red-700! text-white! hover:bg-red-800!" : "primary"}
              onClick={() => {
                confirmation.current?.close();
                const action = canEdit ? "end" : "reopen";
                void update(action, "/" + action, {});
              }}
            >
              {canEdit ? "End judging" : "Reopen judging"}
            </button>
          </div>
        </dialog>
        {dashboard && status !== "setup" && (
          <div
            className="h-2.5 overflow-hidden rounded-full bg-slate-200"
            role="progressbar"
            aria-label="Estimated review progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={reviewProgress}
          >
            <div
              className="h-full rounded-full bg-orange-500 transition-[width]"
              style={{ width: `${reviewProgress}%` }}
            />
          </div>
        )}
        {(error || loadError) && (
          <p role="alert" className="text-red-800!">
            {error || loadError}
          </p>
        )}
        {!dashboard && !loadError && <p role="status">Loading dashboard…</p>}
        {dashboard && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap gap-1" aria-label="Dashboard view">
                {(Object.keys(tabs) as (keyof typeof tabs)[]).map((item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() => {
                      setTab(item);
                      setQuery("");
                    }}
                    aria-pressed={tab === item}
                    className={tab === item ? "primary" : ""}
                  >
                    {tabs[item]}
                  </button>
                ))}
              </div>
              {tab !== "summary" && (
                <input
                  className="min-w-0 grow"
                  type="search"
                  placeholder={
                    tab === "log" ? "Search judges, projects, tables or notes" : `Search ${tabs[tab].toLowerCase()}`
                  }
                  aria-label={`Search ${tabs[tab].toLowerCase()}`}
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              )}
              {tab === "judges" && (
                <button type="button" aria-pressed={oldestFirst} onClick={() => setOldestFirst((value) => !value)}>
                  Sort by longest on batch
                </button>
              )}
            </div>

            {tab === "judges" && (
              <JudgeActivity
                judges={judges}
                status={status}
                now={clock + offset}
                canEdit={canEdit}
                pending={pending}
                update={update}
                onView={setViewingJudge}
              />
            )}
            {tab === "teams" && (
              <TeamActivity teams={teams} target={target} canEdit={canEdit} pending={pending} update={update} />
            )}
            {tab === "summary" && <DashboardSummary {...summary} />}
            {tab === "log" && <BatchLog batches={batches} loadError={loadError} status={status} onView={setBatchId} />}
            {((tab === "judges" && !judges.length) || (tab === "teams" && !teams.length)) && <p>No {tab} to show.</p>}
          </>
        )}
      </section>
      {batchId && (
        <BatchDetails
          path={path + "/batch-log/" + batchId}
          onClose={() => setBatchId(undefined)}
          onSaved={() => setRefresh((value) => value + 1)}
        />
      )}
      {viewingJudge && (
        <OrganizerJudgeView
          key={viewingJudge.id}
          base={base}
          judgeId={viewingJudge.id}
          judgeName={viewingJudge.name}
          onClose={() => setViewingJudge(undefined)}
          onUpdated={() => setRefresh((value) => value + 1)}
        />
      )}
    </div>
  );
}
