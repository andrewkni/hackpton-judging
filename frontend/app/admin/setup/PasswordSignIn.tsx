"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { request } from "../../../lib/api";

export default function PasswordSignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      await request("/api/organizer-accounts/login", {
        identifier: fields.get("identifier"),
        password: fields.get("password"),
      });
      onSignedIn();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="route-transition mx-auto max-w-md p-5">
      <h1>Organizer sign-in</h1>
      <form className="mt-4 grid gap-4" onSubmit={signIn}>
        <label>
          Username or email
          <input name="identifier" autoComplete="username" autoCapitalize="none" maxLength={254} required />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required maxLength={128} />
        </label>
        {error && (
          <p role="alert" className="text-red-800!">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <aside className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
        <h2 className="text-sm! font-semibold">Forgot your username or password?</h2>
        <p className="mt-1">Only the app owner can create the organizer account or reset its password.</p>
        <a
          className="mt-2 inline-block font-semibold underline underline-offset-4 hover:text-orange-800"
          href="https://github.com/andrewkni/hackpton-judging/blob/main/docs/setup.md#2-organizer-access"
          target="_blank"
          rel="noreferrer"
        >
          View account instructions on GitHub
        </a>
      </aside>
      <aside className="mt-3 rounded-lg border border-orange-200 bg-orange-50 p-4 text-sm">
        <p>If you are a judge or company representative, please use Judge sign-in.</p>
        <Link
          className="mt-2 inline-block font-semibold underline underline-offset-4 hover:text-orange-800"
          href="/judge"
        >
          Go to Judge sign-in
        </Link>
      </aside>
      <Link className="mt-4 inline-block text-sm underline" href="/">
        Home
      </Link>
    </section>
  );
}
