"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError, request } from "../../../lib/api";

type Outcome = "evaluated" | "absent" | null;
type Project = { name: string; table: number | null; room: string | null; sample: boolean };
type Progress = { outcomes: Outcome[]; ranking: number[]; version: number };
type Attempt = Progress & { projects: Project[]; submitted_at: string | null };
type Practice = { event_name: string; judge_name: string; open: boolean; needs_building: boolean; attempt: Attempt | null };

export default function JudgePractice({ eventId }: { eventId: string }) {
  const base = `/${eventId}/practice`;
  const [view, setView] = useState<Practice>();
  const [login, setLogin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Progress>();
  const [retrySubmission, setRetrySubmission] = useState(false);

  async function load() {
    setBusy(true);
    setError("");
    try {
      setView(await api<Practice>(base + "/attempt", {}));
      setDraft(undefined);
      setLogin(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setLogin(true);
      else setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, [base]);

  const waiting = !!view && !view.open && !view.attempt?.submitted_at && !login;
  useEffect(() => {
    if (!waiting) return;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const updated = await api<Practice>(base + "/attempt", {});
        if (active) setView(updated);
      } catch (err) {
        if (active && err instanceof ApiError && err.status === 401) setLogin(true);
      }
    }, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [base, waiting]);

  async function save(progress: Progress, submit = false) {
    setDraft(progress);
    setRetrySubmission(submit);
    setBusy(true);
    setError("");
    try {
      const response = submit
        ? await api<Practice>(base + "/submit", progress)
        : await api<Practice>(base + "/attempt", progress, "PATCH");
      setView(response);
      setDraft(undefined);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setLogin(true);
      else setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    try {
      await request("/api/judge-access/sign-out", {});
      setView(undefined);
      setDraft(undefined);
      setError("");
      setLogin(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (login) return <main className="wrap py-6">
    <section className="mx-auto max-w-md p-5">
      <h1>Judge portal</h1>
      <p className="mt-2">Sign in with your event ID and the personal code from check-in.</p>
      <Link className="primary mt-4 inline-block rounded-lg px-4 py-3 font-semibold" href="/judge">Judge sign-in</Link>
    </section>
  </main>;

  const attempt = view?.attempt;
  const progress = draft ?? attempt;
  const editable = !!view?.open && !!attempt && !attempt.submitted_at;
  const ranked = progress?.ranking ?? [];
  const evaluated = progress?.outcomes.flatMap((outcome, index) => outcome === "evaluated" ? [index + 1] : []) ?? [];
  const rankCount = Math.min(3, evaluated.length);
  const finishedVisits = !!progress && progress.outcomes.every(outcome => outcome !== null);

  return <main className="wrap max-w-xl! space-y-4 px-1 py-5">
    <section className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h1>Practice round</h1>
          {view && <p>{view.event_name} · {view.judge_name}</p>}
        </div>
        {view && <button type="button" disabled={busy} onClick={() => void signOut()}>Sign out</button>}
      </div>
      <p className="mt-3">Practice rankings do not affect live judging.</p>
      {attempt?.submitted_at && <p className="mt-3 font-semibold text-green-800!" role="status">Practice submitted. You’re done.</p>}
      {view && !view.open && !attempt?.submitted_at && <p className="mt-3">{view.needs_building
        ? "Waiting for your building assignment." : "Practice is closed. This page checks for updates automatically."}</p>}
      {busy && <p className="mt-3" role="status">{draft ? "Saving progress…" : "Loading…"}</p>}
      {error && <p className="mt-3 text-red-800!" role="alert">{error}</p>}
      {(!view?.open || error) && !busy && <div className="mt-3 flex flex-wrap gap-2">
        {draft && editable && <button type="button" onClick={() => void save(draft, retrySubmission)}>
          {retrySubmission ? "Retry submission" : "Retry saving"}
        </button>}
        <button type="button" onClick={() => void load()}>Reload saved batch</button>
      </div>}
    </section>

    {attempt && progress && <fieldset disabled={busy || !editable || !!draft} className="grid min-w-0 gap-4">
      <section className="p-4">
        <h2>Visits</h2>
        <ul className="mt-2 divide-y divide-slate-200">
          {attempt.projects.map((project, index) => <li key={index} className="py-3">
            <div><strong>{project.name}</strong>
              <p>{project.sample ? `Sample location ${index + 1}` : `Table ${project.table} · ${project.room}`}</p>
            </div>
            <div className="mt-2 flex gap-2">
              {(["evaluated", "absent"] as const).map(outcome => <button type="button" key={outcome}
                aria-label={`${outcome === "evaluated" ? "Evaluated" : "Absent"} · ${project.name}`}
                aria-pressed={progress.outcomes[index] === outcome}
                className={progress.outcomes[index] === outcome ? "primary" : ""}
                onClick={() => {
                  if (progress.outcomes[index] === outcome) return;
                  const outcomes = progress.outcomes.map((value, i) => i === index ? outcome : value);
                  const ranking = outcome === "absent" ? ranked.filter(id => id !== index + 1) : ranked;
                  void save({ outcomes, ranking, version: progress.version });
                }}>{outcome === "evaluated" ? "Evaluated" : "Absent"}</button>)}
            </div>
          </li>)}
        </ul>
      </section>

      <section className="p-4">
        <h2>Practice ranking</h2>
        {!finishedVisits ? <p className="mt-2">Mark every visit before ranking.</p> :
          <p className="mt-2">{rankCount ? `Rank your top ${rankCount} evaluated ${rankCount === 1 ? "project" : "projects"}.` :
            "All projects were marked absent. You can submit without a ranking."}</p>}
        <div className="mt-3 grid gap-3">
          {Array.from({ length: finishedVisits ? rankCount : 0 }, (_, index) =>
            <label key={index}>Place {index + 1}
              <select value={ranked[index] ?? ""} disabled={index > ranked.length} onChange={event => {
                const selected = Number(event.target.value);
                const ranking = [...ranked];
                if (selected) ranking[index] = selected;
                else ranking.splice(index);
                void save({ outcomes: progress.outcomes, ranking, version: progress.version });
              }}>
                <option value="">Choose a project</option>
                {evaluated.filter(id => id === ranked[index] || !ranked.includes(id)).map(id =>
                  <option key={id} value={id}>{attempt.projects[id - 1].name}</option>)}
              </select>
            </label>)}
        </div>
        {editable && <button type="button" className="primary mt-4 w-full"
          disabled={!finishedVisits || ranked.length !== rankCount}
          onClick={() => void save({ outcomes: progress.outcomes, ranking: ranked, version: progress.version }, true)}>
          Submit practice
        </button>}
      </section>
    </fieldset>}
  </main>;
}
