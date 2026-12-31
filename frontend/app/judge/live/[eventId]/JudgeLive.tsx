"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, request } from "../../../../lib/api";
import BatchForm, { UnsavedNotes, type Attempt, type Progress } from "../../BatchForm";
import JudgeWorkspace from "../../JudgeWorkspace";
import { judgePollDelay, judgeStatus } from "../../live-status";
import { pollWhileVisible } from "../../../../lib/polling";

type Batch = Attempt & { id: string; notes: string };
type LiveProgress = Progress & { notes?: string };
type View = {
  event_name: string;
  judge_name: string;
  status: string;
  paused: boolean;
  last_batch_state: string | null;
  attempt: Batch | null;
};

export default function JudgeLive({ eventId }: { eventId: string }) {
  const router = useRouter();
  const base = "/" + eventId + "/live/judge";
  const [view, setView] = useState<View>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [signedOut, setSignedOut] = useState(false);
  const [busy, setBusy] = useState(false);
  const [savingNotes, setSavingNotes] = useState(false);
  const [requested, setRequested] = useState(false);
  const [submitPhase, setSubmitPhase] = useState<"submitted" | "fetching">();
  const [retry, setRetry] = useState<{ path: string; data: LiveProgress; submit: boolean }>();
  const [notes, setNotes] = useState<{ batchId: string; value: string }>();
  const [unsavedNotes, setUnsavedNotes] = useState<string>();
  const latestNotes = useRef<string | undefined>(undefined);
  const viewRef = useRef<View | undefined>(undefined);
  const hasLoadedView = useRef(false);
  const cooldownElapsed = useRef(false);
  const prefetchedBatch = useRef(false);
  const [newBatchNotice, setNewBatchNotice] = useState<{ id: string; number: number }>();

  const receiveView = useCallback((updated: View, announceNewBatch = false) => {
    if (updated.status === "closed" || updated.attempt?.id !== viewRef.current?.attempt?.id) {
      if (latestNotes.current && latestNotes.current !== viewRef.current?.attempt?.notes) {
        setUnsavedNotes(latestNotes.current);
      }
      setRetry(undefined);
      setNotes(undefined);
      latestNotes.current = undefined;
    }
    if (updated.status === "closed") {
      setRequested(false);
      setSubmitPhase(undefined);
      setNewBatchNotice(undefined);
    } else if (announceNewBatch && hasLoadedView.current && !viewRef.current?.attempt && updated.attempt) {
      setNewBatchNotice({ id: updated.attempt.id, number: updated.attempt.batch_number ?? 1 });
    }
    viewRef.current = updated;
    hasLoadedView.current = true;
    setView(updated);
  }, []);

  const failed = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) setSignedOut(true);
    else setError((error as Error).message);
  }, []);

  // Keep the version that the author saw while editing. A background
  // refresh must not silently rebase their notes onto another device's edit.
  const editingNotes = notes && notes.batchId === view?.attempt?.id && notes.value !== view.attempt.notes;
  useEffect(() => {
    if (busy || signedOut) return;
    let active = true;
    let refreshFailed = false;
    async function refresh() {
      try {
        const updated = await api<View>(base);
        if (!active) return;
        const draft = viewRef.current?.attempt;
        if (latestNotes.current !== undefined && draft && draft.id === updated.attempt?.id) {
          // Show the cutoff immediately, keeping the original draft version.
          updated.attempt = draft;
        }
        if (updated.status === "setup") {
          router.replace("/practice/" + eventId);
          return;
        }
        if (updated.last_batch_state === "abandoned" && updated.paused) {
          setRequested(false);
          setRetry(undefined);
        }
        receiveView(updated, true);
        if (["waiting", "awaiting_submissions", "insufficient_teams"].includes(updated.status)) setRequested(true);
        refreshFailed = false;
        setLoadError("");
      } catch (error) {
        if (active) {
          refreshFailed = true;
          if (error instanceof ApiError && error.status === 401) setSignedOut(true);
          else setLoadError((error as Error).message);
        }
      }
    }
    // Mutations already return a fresh view. Resume the timer without a duplicate GET.
    const stopPolling = pollWhileVisible(refresh, () => (refreshFailed ? 10_000 : judgePollDelay(viewRef.current)), {
      immediate: !hasLoadedView.current,
    });
    return () => {
      active = false;
      stopPolling();
    };
  }, [base, busy, eventId, receiveView, router, signedOut]);

  useEffect(() => {
    if (!newBatchNotice || submitPhase) return;
    const timer = window.setTimeout(() => setNewBatchNotice(undefined), 6000);
    return () => window.clearTimeout(timer);
  }, [newBatchNotice, submitPhase]);

  const getBatch = useCallback(
    async (duringCooldown = false) => {
      setBusy(true);
      setError("");
      try {
        const updated = await api<View>(base + "/batch", {});
        receiveView(updated, true);
        setRequested(["waiting", "awaiting_submissions", "insufficient_teams"].includes(updated.status));
        if (duringCooldown) {
          prefetchedBatch.current = true;
          if (cooldownElapsed.current) setSubmitPhase(undefined);
        } else setSubmitPhase(undefined);
      } catch (error) {
        setRequested(duringCooldown);
        if (duringCooldown) {
          prefetchedBatch.current = true;
          if (cooldownElapsed.current) setSubmitPhase(undefined);
        } else setSubmitPhase(undefined);
        failed(error);
      } finally {
        setBusy(false);
      }
    },
    [base, failed, receiveView],
  );

  useEffect(() => {
    if (submitPhase !== "submitted") return;
    const timer = window.setTimeout(() => {
      cooldownElapsed.current = true;
      setSubmitPhase(prefetchedBatch.current ? undefined : "fetching");
    }, 10_000);
    return () => window.clearTimeout(timer);
  }, [getBatch, submitPhase]);

  // Only retry automatically after the judge has requested work during this visit.
  useEffect(() => {
    if (
      !busy &&
      requested &&
      !submitPhase &&
      !view?.attempt &&
      !view?.paused &&
      !signedOut &&
      view?.status === "ready"
    ) {
      void getBatch();
    }
  }, [view, busy, requested, signedOut, submitPhase, getBatch]);

  const save = useCallback(
    async (path: string, data: LiveProgress, submit: boolean, notesOnly = false) => {
      setSavingNotes(notesOnly);
      setBusy(true);
      setError("");
      try {
        const updated = await api<View>(path, data, submit ? undefined : "PATCH");
        if (latestNotes.current === data.notes) latestNotes.current = undefined;
        receiveView(updated);
        setRetry(undefined);
        setNotes((previous) => (previous?.value === data.notes ? undefined : previous));
        if (submit) {
          setRequested(false);
          setNewBatchNotice(undefined);
          const shouldPrefetch = ["ready", "waiting", "awaiting_submissions", "insufficient_teams"].includes(
            updated.status,
          );
          cooldownElapsed.current = false;
          prefetchedBatch.current = false;
          setSubmitPhase(shouldPrefetch ? "submitted" : undefined);
          if (shouldPrefetch) window.setTimeout(() => void getBatch(true), 0);
        }
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) {
          if (latestNotes.current && latestNotes.current !== viewRef.current?.attempt?.notes) {
            setUnsavedNotes(latestNotes.current);
          }
          latestNotes.current = undefined;
          setRetry(undefined);
          setNotes(undefined);
          setRequested(false);
          try {
            receiveView(await api<View>(base));
            setError(error.message);
          } catch (refreshError) {
            failed(refreshError);
          }
        } else {
          setRetry({ path, data, submit });
          failed(error);
        }
      } finally {
        setSavingNotes(false);
        setBusy(false);
      }
    },
    [base, failed, getBatch, receiveView],
  );

  useEffect(() => {
    const batch = view?.attempt;
    if (
      !notes ||
      !batch ||
      notes.batchId !== batch.id ||
      notes.value === batch.notes ||
      busy ||
      retry ||
      signedOut ||
      view?.status !== "judging"
    )
      return;
    const timer = window.setTimeout(() => {
      void save(
        base + "/batches/" + batch.id,
        {
          outcomes: batch.outcomes,
          ranking: batch.ranking,
          version: batch.version,
          notes: notes.value,
        },
        false,
        true,
      );
    }, 700);
    return () => window.clearTimeout(timer);
  }, [base, busy, notes, retry, save, signedOut, view]);

  async function signOut() {
    if ((retry || editingNotes || unsavedNotes) && !window.confirm("Discard unsaved changes and sign out?")) return;
    setBusy(true);
    try {
      await request("/api/judge-access/sign-out", {});
      router.replace("/judge");
    } catch (error) {
      failed(error);
    } finally {
      setBusy(false);
    }
  }

  const recoveredDraft = <UnsavedNotes value={unsavedNotes} dismiss={() => setUnsavedNotes(undefined)} />;
  if (signedOut)
    return (
      <main className="wrap py-6">
        <section className="p-4">
          <h1>Judge portal</h1>
          {editingNotes && <UnsavedNotes value={notes?.value} dismiss={() => setNotes(undefined)} />}
          {recoveredDraft}
          <p>Sign in with the event ID and your personal code.</p>
          <Link className="mt-3 inline-block underline" href="/judge">
            Judge sign-in
          </Link>
        </section>
      </main>
    );

  const batch = view?.attempt;
  const closed = view?.status === "closed";
  const workloadComplete = view?.status === "workload_limit" && !batch;
  const buildingComplete = view?.status === "building_complete" && !batch;
  if (closed || workloadComplete || buildingComplete)
    return (
      <main className="wrap max-w-xl! space-y-4 px-1 py-5">
        <JudgeWorkspace
          title="Live judging"
          eventName={view?.event_name}
          judgeName={view?.judge_name}
          signOutDisabled={busy}
          onSignOut={() => void signOut()}
        >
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
            {error && (
              <p role="alert" className="text-red-800!">
                {error}
              </p>
            )}
            {closed ? (
              <>
                <h2>Congratulations!</h2>
                <p className="mt-3">The organizer has closed general judging.</p>
                <p className="mt-2 font-semibold text-green-900">
                  Please stay for final judging and any further instructions.
                </p>
                {batch && <p className="mt-3">Your unfinished batch is on hold. Only submitted reviews count.</p>}
              </>
            ) : workloadComplete ? (
              <>
                <h2>Congratulations!</h2>
                <p className="mt-3">You’ve met your obligation for general judging.</p>
                <p className="mt-2 font-semibold text-green-900">Please stay for final judging.</p>
              </>
            ) : (
              <>
                <h2>Congratulations!</h2>
                <p className="mt-3">All teams in your building have been sufficiently judged.</p>
                <p className="mt-2 font-semibold text-green-900">Please stay for final judging.</p>
                <p className="mt-4 text-slate-700">
                  Feel free to take a break for now. We’ll let you know if we need more judges to help in other
                  buildings.
                </p>
              </>
            )}
          </section>
        </JudgeWorkspace>
        {recoveredDraft}
      </main>
    );

  const draftNotes = notes?.batchId === batch?.id ? notes?.value : undefined;
  const noteValue = draftNotes ?? batch?.notes ?? "";
  const waitingForTeams =
    !submitPhase && !batch && !!view && ["waiting", "awaiting_submissions", "insufficient_teams"].includes(view.status);
  const canRequest = !submitPhase && view?.status === "ready" && !batch && !view.paused;
  const waitMessage =
    view?.status === "insufficient_teams"
      ? "There aren’t enough eligible teams for a batch right now. Please wait; this screen will update automatically when a batch is available."
      : view?.status === "awaiting_submissions"
        ? "Teams are currently being reviewed by other judges. Please wait; this screen will update automatically when a batch is available."
        : "Eligible teams are currently reserved for other judges. Please wait; this screen will update automatically when a batch is available.";

  return (
    <main className="wrap max-w-xl! space-y-4 px-1 py-5">
      <JudgeWorkspace
        title="Live judging"
        eventName={view?.event_name}
        judgeName={view?.judge_name}
        signOutDisabled={busy || (!!editingNotes && !retry)}
        onSignOut={view ? () => void signOut() : undefined}
      >
        {!submitPhase && !waitingForTeams && (
          <p role="status">
            {view ? judgeStatus[view.status] : "Loading judging status…"}
            {batch && view?.paused && " · Paused after this batch"}
          </p>
        )}
        {!submitPhase && view?.status === "ready" && (
          <p className="text-sm text-slate-600">Good luck and have fun! - The HackPrinceton team</p>
        )}
        {!batch && view?.last_batch_state === "abandoned" && <p>Your previous batch was abandoned by an organizer.</p>}
        {(error || loadError) && (
          <p role="alert" className="text-red-800!">
            {error || loadError}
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
        {retry && (
          <button
            type="button"
            className="justify-self-start"
            disabled={busy}
            onClick={() => void save(retry.path, retry.data, retry.submit)}
          >
            Retry {retry.submit ? "submission" : "save"}
          </button>
        )}
        {canRequest && (
          <button type="button" className="primary justify-self-start" disabled={busy} onClick={() => void getBatch()}>
            Get a batch
          </button>
        )}
      </JudgeWorkspace>
      {recoveredDraft}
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
      {!submitPhase && newBatchNotice && newBatchNotice.id === batch?.id && (
        <div
          className="rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-orange-950"
          role="status"
          aria-live="polite"
        >
          <strong>Here’s your next batch!</strong> Batch #{newBatchNotice.number} is ready.
        </div>
      )}
      {submitPhase && (
        <section className="p-5 text-center" role="status" aria-live="polite">
          <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800">
            {submitPhase === "submitted" ? "✓" : "…"}
          </div>
          <h2>{submitPhase === "submitted" ? "Batch submitted" : "Fetching next batch…"}</h2>
          <p className="mt-2">
            {submitPhase === "submitted"
              ? "Your results are saved. We’ll check for your next batch in 10 seconds."
              : "Please wait while we check for your next batch."}
          </p>
        </section>
      )}
      {!submitPhase && batch && (
        <BatchForm
          key={batch.id}
          attempt={batch}
          progress={retry?.data ?? batch}
          editable={view?.status === "judging"}
          disabled={busy || !!retry}
          submitLabel="Submit batch"
          confirmVisits
          notes={{
            value: noteValue,
            dirty: noteValue !== batch.notes,
            autoSave: true,
            saving: savingNotes,
            error: !!retry && noteValue !== batch.notes,
            onChange: (value) => {
              const reverted = !savingNotes && value === batch.notes;
              latestNotes.current = reverted ? undefined : value;
              setNotes(reverted ? undefined : { batchId: batch.id, value });
            },
          }}
          onSave={(progress, submit = false) =>
            void save(
              base + "/batches/" + batch.id + (submit ? "/submit" : ""),
              { ...progress, notes: draftNotes },
              submit,
            )
          }
        />
      )}
    </main>
  );
}
