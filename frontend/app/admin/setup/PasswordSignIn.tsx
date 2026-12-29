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
      await request("/api/organizer-accounts/login", { identifier: fields.get("identifier"), password: fields.get("password") });
      onSignedIn();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="mx-auto max-w-md p-5">
    <h1>Organizer sign-in</h1>
    <form className="mt-4 grid gap-4" onSubmit={signIn}>
      <label>Username or email<input name="identifier" autoComplete="username" autoCapitalize="none" maxLength={254} required/></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={128}/></label>
      {error && <p role="alert" className="text-red-800!">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
    <Link className="mt-4 inline-block text-sm underline" href="/">Home</Link>
  </section>;
}
