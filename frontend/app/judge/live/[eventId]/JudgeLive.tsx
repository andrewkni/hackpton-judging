"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, request } from "../../../../lib/api";
import BatchForm, { type Attempt, type Progress } from "../../BatchForm";
import JudgeWorkspace from "../../JudgeWorkspace";
import { judgeStatus } from "../../live-status";
import { pollWhileVisible } from "../../../../lib/polling";

type Batch = Attempt & { id: string; notes: string };
type LiveProgress = Progress & { notes?: string };
type View = {
  event_name: string; judge_name: string; status: string; paused: boolean;
  last_batch_state: string | null; attempt: Batch | null;
};

export default function JudgeLive({ eventId }: { eventId: string }) {
  const router = useRouter();
  const base = "/" + eventId + "/live/judge";
  const [view, setView] = useState<View>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [signedOut, setSignedOut] = useState(false);
  const [busy, setBusy] = useState(false);
  const [requested, setRequested] = useState(false);
  const [submitPhase, setSubmitPhase] = useState<"submitted" | "fetching">();
  const [retry, setRetry] = useState<{ path: string; data: LiveProgress; submit: boolean }>();
  const [notes, setNotes] = useState<{ batchId: string; value: string }>();
  const viewRef = useRef<View | undefined>(undefined);
  const hasLoadedView = useRef(false);
  const [newBatchNotice, setNewBatchNotice] = useState<{ id: string; number: number }>();

  const receiveView = useCallback((updated: View, announceNewBatch = false) => {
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
    let inFlight = false;
    async function refresh() {
      if (inFlight) return;
      inFlight = true;
      try {
        const updated = await api<View>(base);
        if (!active) return;
        const draft = viewRef.current?.attempt;
        if (editingNotes && draft && draft.id === updated.attempt?.id) {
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
        setLoadError("");
      } catch (error) {
        if (active) {
          if (error instanceof ApiError && error.status === 401) setSignedOut(true);
          else setLoadError((error as Error).message);
        }
      } finally {
        inFlight = false;
      }
    }
    const stopPolling = pollWhileVisible(refresh, 5000);
    return () => { active = false; stopPolling(); };
  }, [base, busy, editingNotes, eventId, receiveView, router, signedOut]);

  useEffect(() => {
    if (!newBatchNotice) return;
    const timer = window.setTimeout(() => setNewBatchNotice(undefined), 6000);
    return () => window.clearTimeout(timer);
  }, [newBatchNotice]);

  const getBatch = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const updated = await api<View>(base + "/batch", {});
      receiveView(updated, true);
      setRequested(updated.status === "waiting" || updated.status === "awaiting_submissions");
      setSubmitPhase(undefined);
    } catch (error) {
      setRequested(false);
      setSubmitPhase(undefined);
      failed(error);
    } finally {
      setBusy(false);
    }
  }, [base, failed, receiveView]);

  useEffect(() => {
    if (submitPhase !== "submitted") return;
    const timer = window.setTimeout(() => {
      setSubmitPhase("fetching");
      void getBatch();
    }, 10_000);
    return () => window.clearTimeout(timer);
  }, [getBatch, submitPhase]);

  // Only retry automatically after the judge has requested work during this visit.
  useEffect(() => {
    if (!busy && requested && !view?.attempt && !view?.paused && !signedOut && view?.status === "ready") {
      void getBatch();
    }
  }, [view, busy, requested, signedOut]);

  async function save(path: string, data: LiveProgress, submit: boolean) {
    setBusy(true);
    setError("");
    try {
      const updated = await api<View>(path, data, submit ? undefined : "PATCH");
      receiveView(updated);
      setRetry(undefined);
      setNotes(previous => previous?.value === data.notes ? undefined : previous);
      if (submit) {
        setRequested(false);
        setNewBatchNotice(undefined);
        setSubmitPhase(updated.status === "workload_limit" ? undefined : "submitted");
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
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
      setBusy(false);
    }
  }

  async function signOut() {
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

  if (signedOut) return <main className="wrap py-6"><section className="p-4">
    <h1>Judge portal</h1>
    <p>Sign in with the event ID and your personal code.</p>
    <Link className="mt-3 inline-block underline" href="/judge">Judge sign-in</Link>
  </section></main>;

  const batch = view?.attempt;
  const closed = view?.status === "closed";
  if (closed || (view?.status === "workload_limit" && !batch)) return <main className="wrap max-w-xl! px-1 py-5">
    <section className="p-6 text-center" role="status">
      <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800" aria-hidden="true">
        ✓
      </div>
      {error && <p role="alert" className="text-red-800!">{error}</p>}
      <h1>{closed ? "Judging has ended" : "Congratulations!"}</h1>
      {!closed && <p className="mt-3">You have met the specified batch limit.</p>}
      {closed && batch && <p className="mt-3">Your unfinished batch is on hold. Only submitted reviews count.</p>}
      <p className="mt-2">Thank you so much for volunteering to judge!</p>
    </section>
  </main>;

  const draftNotes = notes?.batchId === batch?.id ? notes?.value : undefined;
  const noteValue = draftNotes ?? batch?.notes ?? "";
  const canRequest = !submitPhase && view && !batch && !view.paused && ["ready", "waiting", "awaiting_submissions", "insufficient_teams"].includes(view.status);

  return <main className="wrap max-w-xl! space-y-4 px-1 py-5">
    <JudgeWorkspace title="Live judging" eventName={view?.event_name} judgeName={view?.judge_name}
      signOutDisabled={busy} onSignOut={view ? () => void signOut() : undefined}>
      <p role="status">{view ? judgeStatus[view.status] : "Loading judging status…"}
        {batch && view?.paused && " · Paused after this batch"}</p>
      {!batch && view?.last_batch_state === "abandoned" && <p>Your previous batch was abandoned by an organizer.</p>}
      {(error || loadError) && <p role="alert" className="text-red-800!">{error || loadError}</p>}
      {retry && <button type="button" className="justify-self-start" disabled={busy}
        onClick={() => void save(retry.path, retry.data, retry.submit)}>Retry {retry.submit ? "submission" : "save"}</button>}
      {canRequest && <button type="button" className="primary justify-self-start" disabled={busy}
        onClick={() => void getBatch()}>Get a batch</button>}
    </JudgeWorkspace>
    {newBatchNotice && <div className="rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-orange-950" role="status" aria-live="polite">
      <strong>Here’s your next batch!</strong> Batch #{newBatchNotice.number} is ready.
    </div>}
    {submitPhase && <section className="p-5 text-center" role="status" aria-live="polite">
      <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-orange-100 text-xl font-bold text-orange-800">
        {submitPhase === "submitted" ? "✓" : "…"}
      </div>
      <h2>{submitPhase === "submitted" ? "Batch submitted" : "Fetching next batch…"}</h2>
      <p className="mt-2">{submitPhase === "submitted"
        ? "Your results are saved. We’ll check for your next batch in 10 seconds."
        : "Please wait while we check for your next batch."}</p>
    </section>}
    {!submitPhase && batch && <BatchForm key={batch.id} attempt={batch} progress={retry?.data ?? batch}
      editable={view?.status === "judging"} disabled={busy || !!retry} submitLabel="Submit batch" confirmVisits
      notes={{ value: noteValue, dirty: noteValue !== batch.notes, onChange: value => setNotes({ batchId: batch.id, value }) }}
      onSave={(progress, submit = false) => void save(
        base + "/batches/" + batch.id + (submit ? "/submit" : ""), { ...progress, notes: draftNotes }, submit,
      )}/>}
  </main>;
}
