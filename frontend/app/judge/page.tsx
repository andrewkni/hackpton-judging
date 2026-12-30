"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { request } from "../../lib/api";

export default function JudgeSignIn() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const result = await request<{ event_id: string; event_status: string }>("/api/judge-access/redeem", {
        event_id: form.get("event_id"),
        code: form.get("code"),
      });
      router.replace((result.event_status === "live" ? "/judge/live/" : "/practice/") + result.event_id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="wrap py-8">
      <section className="route-transition mx-auto max-w-md p-5">
        <h1>Judge sign-in</h1>
        <p className="mt-2">Enter the event ID and the personal code you received at check-in.</p>
        <form className="mt-4 grid gap-4" onSubmit={signIn} autoComplete="off">
          <label>
            Event ID
            <input name="event_id" autoCapitalize="characters" spellCheck={false} maxLength={32} required />
          </label>
          <label>
            Personal code
            <input
              name="code"
              type="password"
              autoCapitalize="characters"
              spellCheck={false}
              autoComplete="off"
              maxLength={64}
              required
            />
          </label>
          {error && (
            <p className="text-red-800!" role="alert">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "Signing in…" : "Open judge portal"}
          </button>
        </form>
        <Link className="mt-4 inline-block text-sm underline" href="/">
          Home
        </Link>
      </section>
    </main>
  );
}
