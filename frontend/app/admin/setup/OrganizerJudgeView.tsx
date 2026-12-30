"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import BatchForm, { UnsavedNotes, type Attempt, type Outcome, type Progress } from "../../judge/BatchForm";
import JudgeWorkspace from "../../judge/JudgeWorkspace";
import { judgeStatus } from "../../judge/live-status";
import { api, ApiError } from "../../../lib/api";
import { pollWhileVisible } from "../../../lib/polling";

type View = {
  event_name: string;
  judge_name: string;
  status: string;
  paused: boolean;
  attempt: (Attempt & { id: string; notes: string; state: string }) | null;
  last_batch_state: string | null;
};
type SavedProgress = Progress & { notes: string };

export default function OrganizerJudgeView({
  base,
  judgeId,
  judgeName,
  onClose,
  onUpdated,
}: {
  base: string;
  judgeId: string;
  judgeName: string;
  onClose: () => void;
  onUpdated: () => void;
}) {
  const endpoint = `${base}/live/judges/${judgeId}/portal`;
  const [view, setView] = useState<View>();
  const [notes, setNotes] = useState("");
  const [unsavedNotes, setUnsavedNotes] = useState<string>();
  const [savingNotes, setSavingNotes] = useState(false);
  const latestNoteEdit = useRef<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submitPhase, setSubmitPhase] = useState<"submitted" | "fetching">();
  const [ready, setReady] = useState(false);
  const requested = useRef(false);
  const acquiring = useRef(false);
  const revision = useRef(0);
  const editingNotes = useRef(false);
  const failedNotes = useRef<string | null>(null);
  const cooldownElapsed = useRef(false);
  const prefetchedBatch = useRef(false);
  const cooldownActive = useRef(false);

  async function acquireBatch(duringCooldown = false) {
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
      requested.current = ["waiting", "awaiting_submissions", "insufficient_teams"].includes(updated.status);
      if (duringCooldown) {
        prefetchedBatch.current = true;
        if (cooldownElapsed.current) {
          cooldownActive.current = false;
          setSubmitPhase(undefined);
        }
      } else {
        cooldownActive.current = false;
        setSubmitPhase(undefined);
      }
    } catch (reason) {
      requested.current = duringCooldown;
      if (duringCooldown) {
        prefetchedBatch.current = true;
        if (cooldownElapsed.current) {
          cooldownActive.current = false;
          setSubmitPhase(undefined);
        }
      } else {
        cooldownActive.current = false;
        setSubmitPhase(undefined);
      }
      setError((reason as Error).message);
    } finally {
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
      // Viewing a judge alone must never reserve teams on their behalf.
      if (updated.attempt || updated.paused || updated.status === "closed") requested.current = false;
      if (requested.current && updated.status === "ready") void acquireBatch(cooldownActive.current);
    } catch (reason) {
      if (token === revision.current) setError((reason as Error).message);
    }
  }

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    setReady(true);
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
      cooldownElapsed.current = true;
      if (prefetchedBatch.current) {
        cooldownActive.current = false;
        setSubmitPhase(undefined);
      } else setSubmitPhase("fetching");
    }, 10000);
    return () => window.clearTimeout(timer);
  }, [submitPhase]);

  async function save(progress: Progress, submit = false, notesOnly = false) {
    const batch = view?.attempt;
    if (!batch) return;
    latestNoteEdit.current = undefined;
    setSavingNotes(notesOnly);
    setBusy(true);
    setError("");
    revision.current++;
    acquiring.current = true;
    const payload: SavedProgress = { ...progress, notes };
    const path = `${base}/live/judges/${judgeId}/batches/${batch.id}`;
    try {
      const updated = await api<Pick<View, "status" | "attempt">>(
        path + (submit ? "/submit" : ""),
        payload,
        submit ? undefined : "PATCH",
      );
      setView((previous) =>
        previous ? { ...previous, attempt: submit ? null : updated.attempt, status: updated.status } : previous,
      );
      if (latestNoteEdit.current === undefined || latestNoteEdit.current === updated.attempt?.notes) {
        setNotes(updated.attempt?.notes ?? "");
        editingNotes.current = false;
      }
      failedNotes.current = null;
      if (submit) {
        const shouldPrefetch = ["ready", "waiting", "awaiting_submissions", "insufficient_teams"].includes(
          updated.status,
        );
        cooldownElapsed.current = false;
        prefetchedBatch.current = false;
        cooldownActive.current = shouldPrefetch;
        setSubmitPhase(shouldPrefetch ? "submitted" : undefined);
        if (shouldPrefetch) window.setTimeout(() => void acquireBatch(true), 0);
        onUpdated();
      }
    } catch (reason) {
      if (notes !== batch.notes) failedNotes.current = notes;
      if (latestNoteEdit.current === batch.notes) editingNotes.current = false;
      setError((reason as Error).message);
      if (reason instanceof ApiError && reason.status === 409) {
        const draft = latestNoteEdit.current ?? notes;
        if (draft && draft !== batch.notes) setUnsavedNotes(draft);
        editingNotes.current = false;
      }
      acquiring.current = false;
      void refreshPortal();
    } finally {
      setSavingNotes(false);
      acquiring.current = false;
      setBusy(false);
    }
  }

  const attempt = view?.attempt;
  const progress = attempt && {
    outcomes: attempt.outcomes as Outcome[],
    ranking: attempt.ranking,
    version: attempt.version,
  };

  useEffect(() => {
    if (
      !attempt ||
      !progress ||
      notes === attempt.notes ||
      busy ||
      submitPhase ||
      view?.status !== "judging" ||
      failedNotes.current === notes
    )
      return;
    const timer = window.setTimeout(() => void save(progress, false, true), 700);
    return () => window.clearTimeout(timer);
  }, [attempt, busy, notes, progress, save, submitPhase, view?.status]);

  if (!ready) return null;
  const waitingForTeams =
    !submitPhase &&
    !attempt &&
    !!view &&
    ["waiting", "awaiting_submissions", "insufficient_teams"].includes(view.status);
  const workloadComplete = view?.status === "workload_limit" && !attempt;
  const buildingComplete = view?.status === "building_complete" && !attempt;
  const canWait = !submitPhase && view?.status === "ready";
  const waitMessage =
    view?.status === "insufficient_teams"
      ? "There aren’t enough eligible teams for a batch right now. Please wait; this screen will update automatically when a batch is available."
      : view?.status === "awaiting_submissions"
        ? "Teams are currently being reviewed by other judges. Please wait; this screen will update automatically when a batch is available."
        : "Eligible teams are currently reserved for other judges. Please wait; this screen will update automatically when a batch is available.";

  return createPortal(
    <div className="fixed inset-0 z-[100] overflow-y-auto overscroll-contain bg-[#f6f7f9]">
      <header className="sticky top-0 z-20">
        <div className="wrap flex min-h-16 items-center justify-between gap-3 py-2">
          <span className="text-lg font-bold tracking-tight">HackPrinceton Judging</span>
          <button
            type="button"
            disabled={busy || (editingNotes.current && failedNotes.current === null)}
            onClick={() => {
              if ((!editingNotes.current && !unsavedNotes) || window.confirm("Discard unsaved notes?")) onClose();
            }}
          >
            Back to dashboard
          </button>
        </div>
      </header>
      <main className="wrap max-w-xl! space-y-4 px-1 py-5">
        <JudgeWorkspace title="Live judging" eventName={view?.event_name} judgeName={view?.judge_name ?? judgeName}>
          {!submitPhase && !waitingForTeams && !workloadComplete && !buildingComplete && (
            <p role="status">
              {view ? (judgeStatus[view.status] ?? view.status) : "Loading judging status…"}
              {attempt && view?.paused && " · Paused after this batch"}
            </p>
          )}
          {!submitPhase && view?.status === "ready" && (
            <p className="text-sm text-slate-600">Good luck and have fun! - The HackPrinceton team</p>
          )}
          {view?.last_batch_state === "abandoned" && !attempt && (
            <p>Your previous batch was abandoned by an organizer.</p>
          )}
          {error && (
            <p role="alert" className="text-red-800!">
              {error}
            </p>
          )}
          {view?.paused && (
            <div className="flex gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950" role="status">
              <span
                className="flex size-9 shrink-0 items-center justify-center rounded-full bg-amber-200 text-xl font-bold"
                aria-hidden="true"
              >
                !
              </span>
              <p>You’ve been paused by an organizer. Please reach out to an organizer if you have any questions.</p>
            </div>
          )}
          {view && canWait && !attempt && (
            <button
              type="button"
              className="primary justify-self-start"
              disabled={busy || view.paused}
              onClick={() => {
                requested.current = true;
                void acquireBatch();
              }}
            >
              Get a batch
            </button>
          )}
        </JudgeWorkspace>
        <UnsavedNotes value={unsavedNotes} dismiss={() => setUnsavedNotes(undefined)} />
        {attempt && progress && failedNotes.current === notes && notes !== attempt.notes && (
          <button type="button" disabled={busy} onClick={() => void save(progress, false, true)}>
            Retry saving notes
          </button>
        )}
        {waitingForTeams && (
          <section
            className="flex gap-4 rounded-2xl border border-amber-300 bg-amber-50 p-5 text-amber-950"
            role="status"
            aria-live="polite"
          >
            <div
              className="flex size-11 shrink-0 items-center justify-center rounded-full bg-amber-200 text-2xl font-bold"
              aria-hidden="true"
            >
              !
            </div>
            <div>
              <h2 className="text-lg font-semibold">Waiting for available teams</h2>
              <p className="mt-1">{waitMessage}</p>
            </div>
          </section>
        )}
        {submitPhase && (
          <section className="p-5 text-center" role="status" aria-live="polite">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800">
              {submitPhase === "submitted" ? "✓" : "…"}
            </div>
            <h2>{submitPhase === "submitted" ? "Batch submitted" : "Fetching next batch…"}</h2>
            <p className="mt-2">
              {submitPhase === "submitted"
                ? "The judge’s results are saved. We’ll check for their next batch in 10 seconds."
                : "Please wait while we check for their next batch."}
            </p>
          </section>
        )}
        {!submitPhase && attempt && progress && (
          <BatchForm
            key={attempt.id}
            attempt={attempt}
            progress={progress}
            editable={view?.status === "judging"}
            disabled={busy}
            submitLabel="Submit batch for judge"
            confirmVisits
            notes={{
              value: notes,
              dirty: notes !== attempt.notes,
              autoSave: true,
              saving: savingNotes,
              error: failedNotes.current === notes,
              onChange: (value) => {
                latestNoteEdit.current = value;
                failedNotes.current = null;
                editingNotes.current = savingNotes || value !== attempt.notes;
                setNotes(value);
              },
            }}
            onSave={(value, submit = false) => void save(value, submit)}
          />
        )}
        {(workloadComplete || buildingComplete) && (
          <section
            className="my-4 rounded-2xl border border-green-200 bg-green-50 p-6 text-center sm:p-8"
            role="status"
            aria-live="polite"
          >
            <div
              className="mx-auto mb-4 flex size-16 items-center justify-center rounded-full bg-green-100 text-3xl font-bold text-green-700"
              aria-hidden="true"
            >
              ✓
            </div>
            <h2>Congratulations!</h2>
            {workloadComplete ? (
              <>
                <p className="mt-3">You’ve met your obligation for general judging.</p>
                <p className="mt-2 font-semibold text-green-900">Please stay for final judging.</p>
              </>
            ) : (
              <>
                <p className="mt-3">All teams in your building have been sufficiently judged.</p>
                <p className="mt-2 font-semibold text-green-900">Please stay for final judging.</p>
                <p className="mt-4 text-slate-700">
                  Feel free to take a break for now. We’ll let you know if we need more judges to help in other
                  buildings.
                </p>
              </>
            )}
          </section>
        )}
      </main>
    </div>,
    document.body,
  );
}
