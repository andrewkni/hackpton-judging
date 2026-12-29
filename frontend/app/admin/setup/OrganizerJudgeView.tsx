"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import BatchForm, { type Attempt, type Outcome, type Progress } from "../../judge/BatchForm";
import JudgeWorkspace from "../../judge/JudgeWorkspace";
import { judgeStatus } from "../../judge/live-status";
import { api, ApiError } from "../../../lib/api";
import { pollWhileVisible } from "../../../lib/polling";

type View = {
  event_name: string; judge_name: string; status: string; paused: boolean;
  attempt: (Attempt & { id: string; notes: string; state: string }) | null;
  last_batch_state: string | null;
};
type SavedProgress = Progress & { notes: string };

export default function OrganizerJudgeView({ base, judgeId, judgeName, onClose, onUpdated }: {
  base: string; judgeId: string; judgeName: string; onClose: () => void; onUpdated: () => void;
}) {
  const endpoint = `${base}/live/judges/${judgeId}/portal`;
  const [view, setView] = useState<View>();
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submitPhase, setSubmitPhase] = useState<"submitted" | "fetching">();
  const [ready, setReady] = useState(false);
  const requested = useRef(false);
  const acquiring = useRef(false);
  const revision = useRef(0);
  const editingNotes = useRef(false);

  async function acquireBatch() {
    if (acquiring.current) return;
    acquiring.current = true;
    revision.current++;
    requested.current = false;
    setBusy(true);
    setError("");
    try {
      const updated = await api<View>(`${base}/live/judges/${judgeId}/batch`, {});
      setView(updated);
      setNotes(updated.attempt?.notes ?? "");
      requested.current = updated.status === "waiting" || updated.status === "awaiting_submissions";
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setSubmitPhase(undefined);
      acquiring.current = false;
      setBusy(false);
    }
  }

  async function refreshPortal() {
    if (acquiring.current || editingNotes.current) return;
    const token = ++revision.current;
    try {
      const updated = await api<View>(endpoint);
      if (token !== revision.current || editingNotes.current) return;
      setView(updated);
      setNotes(updated.attempt?.notes ?? "");
      if (updated.attempt || updated.paused) requested.current = false;
      if (requested.current && updated.status === "ready") void acquireBatch();
    } catch (reason) {
      if (token === revision.current) setError((reason as Error).message);
    }
  }

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    setReady(true);
    void refreshPortal();
    const stopPolling = pollWhileVisible(refreshPortal, 4000);
    return () => {
      revision.current++;
      document.body.style.overflow = previousOverflow;
      stopPolling();
    };
  }, [endpoint]);

  useEffect(() => {
    if (submitPhase !== "submitted") return;
    const timer = window.setTimeout(() => {
      setSubmitPhase("fetching");
      void acquireBatch();
    }, 10000);
    return () => window.clearTimeout(timer);
  }, [submitPhase]);

  async function save(progress: Progress, submit = false) {
    const batch = view?.attempt;
    if (!batch) return;
    setBusy(true);
    setError("");
    revision.current++;
    acquiring.current = true;
    const payload: SavedProgress = { ...progress, notes };
    const path = `${base}/live/judges/${judgeId}/batches/${batch.id}`;
    try {
      const updated = await api<Pick<View, "status" | "attempt">>(
        path + (submit ? "/submit" : ""), payload, submit ? undefined : "PATCH",
      );
      setView(previous => previous ? { ...previous, attempt: submit ? null : updated.attempt, status: updated.status } : previous);
      setNotes(updated.attempt?.notes ?? "");
      editingNotes.current = false;
      if (submit) {
        setSubmitPhase(updated.status === "workload_limit" ? undefined : "submitted");
        onUpdated();
      }
    } catch (reason) {
      setError((reason as Error).message);
      if (reason instanceof ApiError && reason.status === 409) editingNotes.current = false;
      acquiring.current = false;
      void refreshPortal();
    } finally {
      acquiring.current = false;
      setBusy(false);
    }
  }

  if (!ready) return null;
  const attempt = view?.attempt;
  const progress = attempt && {
    outcomes: attempt.outcomes as Outcome[], ranking: attempt.ranking, version: attempt.version,
  };
  const canWait = view && ["ready", "waiting", "awaiting_submissions", "insufficient_teams"].includes(view.status);

  return createPortal(<div className="fixed inset-0 z-[100] overflow-y-auto overscroll-contain bg-[#f6f7f9]">
    <header className="sticky top-0 z-20">
      <div className="wrap flex min-h-16 items-center justify-between gap-3 py-2">
        <span className="text-lg font-bold tracking-tight">HackPrinceton Judging</span>
        <button type="button" disabled={busy} onClick={onClose}>Back to dashboard</button>
      </div>
    </header>
    <main className="wrap max-w-xl! space-y-4 px-1 py-5">
      <JudgeWorkspace title="Live judging" eventName={view?.event_name} judgeName={view?.judge_name ?? judgeName}>
        <p role="status">{view ? judgeStatus[view.status] ?? view.status : "Loading judging status…"}
          {attempt && view?.paused && " · Paused after this batch"}</p>
        {view?.last_batch_state === "abandoned" && !attempt && <p>Your previous batch was abandoned by an organizer.</p>}
        {(error) && <p role="alert" className="text-red-800!">{error}</p>}
        {view && canWait && !attempt && !submitPhase && <button type="button" className="primary justify-self-start"
          disabled={busy || view.paused} onClick={() => {
            requested.current = true;
            if (view.status === "ready") void acquireBatch();
          }}>
          {view.status === "ready" ? "Get a batch" : "Wait for an available batch"}
        </button>}
      </JudgeWorkspace>
      {submitPhase && <section className="p-5 text-center" role="status" aria-live="polite">
        <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800">
          {submitPhase === "submitted" ? "✓" : "…"}
        </div>
        <h2>{submitPhase === "submitted" ? "Batch submitted" : "Fetching next batch…"}</h2>
        <p className="mt-2">{submitPhase === "submitted"
          ? "The judge’s results are saved. We’ll check for their next batch in 10 seconds."
          : "Please wait while we check for their next batch."}</p>
      </section>}
      {!submitPhase && attempt && progress && <BatchForm key={attempt.id} attempt={attempt} progress={progress}
        editable={view?.status === "judging"} disabled={busy} submitLabel="Submit batch for judge" confirmVisits
        notes={{ value: notes, dirty: notes !== attempt.notes, onChange: value => {
          editingNotes.current = value !== attempt.notes;
          setNotes(value);
        } }}
        onSave={(value, submit = false) => void save(value, submit)}/>}
      {view?.status === "workload_limit" && !attempt && <section className="p-6 text-center" role="status">
        <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800" aria-hidden="true">✓</div>
        <h2>Congratulations!</h2><p className="mt-3">You have met the specified batch limit.</p>
        <p className="mt-2">Thank you so much for volunteering to judge!</p>
      </section>}
    </main>
  </div>, document.body);
}
