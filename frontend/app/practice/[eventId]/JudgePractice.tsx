"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import BatchForm, { type Attempt, type Progress } from "../../judge/BatchForm";
import JudgeWorkspace from "../../judge/JudgeWorkspace";
import { api, ApiError, request } from "../../../lib/api";

type Practice = { event_status: "setup" | "live" | "closed"; event_name: string; judge_name: string; open: boolean; needs_building: boolean; attempt: Attempt | null };

export default function JudgePractice({ eventId }: { eventId: string }) {
  const router = useRouter();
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

  useEffect(() => {
    if (view?.event_status === "live" || view?.event_status === "closed") router.replace("/judge/live/" + eventId);
  }, [view?.event_status, router, eventId]);

  const waiting = view?.event_status === "setup" && !busy && !login && !draft;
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

  return <main className="wrap max-w-xl! space-y-4 px-1 py-5">
    <JudgeWorkspace title="Practice round" eventName={view?.event_name} judgeName={view?.judge_name}
      signOutDisabled={busy} onSignOut={view ? () => void signOut() : undefined}>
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
    </JudgeWorkspace>

    {attempt && progress && <BatchForm attempt={attempt} progress={progress} editable={editable}
      disabled={busy || !!draft} submitLabel="Submit practice" onSave={(progress, submit) => void save(progress, submit)}/>}
  </main>;
}
