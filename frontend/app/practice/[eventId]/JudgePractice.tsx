"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import BatchForm, { type Attempt, type Progress } from "../../judge/BatchForm";
import JudgeWorkspace from "../../judge/JudgeWorkspace";
import { api, ApiError, request } from "../../../lib/api";
import { pollWhileVisible } from "../../../lib/polling";

type Practice = {
  event_status: "setup" | "live" | "closed";
  event_name: string;
  judge_name: string;
  open: boolean;
  needs_building: boolean;
  attempt: Attempt | null;
};

function freshPracticeView(view: Practice): Practice {
  if (!view.attempt) return view;
  return { ...view, attempt: { ...view.attempt, outcomes: view.attempt.projects.map(() => null), ranking: [] } };
}

export default function JudgePractice({ eventId }: { eventId: string }) {
  const router = useRouter();
  const base = `/${eventId}/practice`;
  const [view, setView] = useState<Practice>();
  const [login, setLogin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Progress>();
  const submitted = !!view?.attempt?.submitted_at;
  const [notes, setNotes] = useState("");
  const [savedNotes, setSavedNotes] = useState("");

  useEffect(() => {
    if (notes === savedNotes) return;
    const timer = window.setTimeout(() => setSavedNotes(notes), 700);
    return () => window.clearTimeout(timer);
  }, [notes, savedNotes]);

  async function load() {
    setBusy(true);
    setError("");
    try {
      const updated = await api<Practice>(base + "/attempt", {});
      setView(freshPracticeView(updated));
      setDraft(undefined);
      setNotes("");
      setSavedNotes("");
      setLogin(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setLogin(true);
      else setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
  }, [base]);

  useEffect(() => {
    if (view?.event_status === "live" || view?.event_status === "closed") router.replace("/judge/live/" + eventId);
  }, [view?.event_status, router, eventId]);

  const shouldPoll = view?.event_status === "setup" && !busy && !login;
  useEffect(() => {
    if (!shouldPoll) return;
    let active = true;
    const stop = pollWhileVisible(async () => {
      try {
        const updated = await api<Practice>(base + "/attempt", {});
        if (active) setView(freshPracticeView(updated));
      } catch (err) {
        if (active && err instanceof ApiError && err.status === 401) setLogin(true);
      }
    }, 5000);
    return () => {
      active = false;
      stop();
    };
  }, [base, shouldPoll]);

  async function save(progress: Progress, submit = false) {
    setDraft(progress);
    setError("");
    if (!submit) return;

    setBusy(true);
    try {
      const updated = await api<Practice>(base + "/complete", {});
      setView(freshPracticeView(updated));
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
      setNotes("");
      setSavedNotes("");
      setError("");
      setLogin(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (login)
    return (
      <main className="wrap py-6">
        <section className="mx-auto max-w-md p-5">
          <h1>Judge portal</h1>
          <p className="mt-2">Sign in with your event ID and the personal code from check-in.</p>
          <Link className="primary mt-4 inline-block rounded-lg px-4 py-3 font-semibold" href="/judge">
            Judge sign-in
          </Link>
        </section>
      </main>
    );

  if (submitted)
    return (
      <main className="wrap max-w-xl! space-y-4 px-1 py-5">
        <JudgeWorkspace
          title="Practice round"
          eventName={view?.event_name}
          judgeName={view?.judge_name}
          signOutDisabled={busy}
          onSignOut={view ? () => void signOut() : undefined}
        >
          <section
            className="my-8 rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm sm:my-12 sm:p-12"
            role="status"
            aria-live="polite"
          >
            <div
              className="mx-auto mb-6 flex size-20 items-center justify-center rounded-full bg-green-100 text-5xl font-bold text-green-700"
              aria-hidden="true"
            >
              ✓
            </div>
            <h2>You are all set!</h2>
            <p className="mt-3 text-lg">You completed the practice round.</p>
            <p className="mt-2 text-slate-600">Thank you so much for supporting HackPrinceton.</p>
            <p className="mt-6 text-sm text-slate-600">
              This page will automatically refresh when live judging begins.
            </p>
          </section>
        </JudgeWorkspace>
      </main>
    );

  const attempt = view?.attempt;
  const progress = draft ?? attempt;
  const editable = !!view?.open && !!attempt && !submitted;
  const practiceBatch = attempt && { ...attempt, batch_number: attempt.batch_number ?? 1 };

  return (
    <main className="wrap max-w-xl! space-y-4 px-1 py-5">
      <JudgeWorkspace
        title="Practice round"
        eventName={view?.event_name}
        judgeName={view?.judge_name}
        signOutDisabled={busy}
        onSignOut={view ? () => void signOut() : undefined}
      >
        <p className="mt-3">Practice rankings do not affect live judging.</p>
        {view && !view.open && !attempt?.submitted_at && (
          <p className="mt-3">
            {view.needs_building
              ? "Waiting for your building assignment."
              : "Practice is closed. This page checks for updates automatically."}
          </p>
        )}
        {busy && (
          <p className="mt-3" role="status">
            {draft ? "Saving progress…" : "Loading…"}
          </p>
        )}
        {error && (
          <p className="mt-3 text-red-800!" role="alert">
            {error}
          </p>
        )}
        {(!view?.open || error) && !busy && (
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={() => void load()}>
              Reload practice batch
            </button>
          </div>
        )}
      </JudgeWorkspace>

      {editable && practiceBatch && progress && (
        <BatchForm
          attempt={practiceBatch}
          progress={progress}
          editable={editable}
          disabled={busy}
          submitLabel="Submit batch"
          confirmVisits
          notes={{ value: notes, dirty: notes !== savedNotes, autoSave: true, onChange: setNotes }}
          onSave={save}
        />
      )}
    </main>
  );
}
