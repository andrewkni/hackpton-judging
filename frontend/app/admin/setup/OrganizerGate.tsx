"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ApiError, request } from "../../../lib/api";
import PasswordSignIn from "./PasswordSignIn";

export default function OrganizerGate({ children }: { children: (signOut: () => void) => ReactNode }) {
  const router = useRouter();
  const [signedIn, setSignedIn] = useState<boolean>();
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      await request("/api/organizer-accounts/session");
      setSignedIn(true);
    } catch (err) {
      setSignedIn(false);
      if (!(err instanceof ApiError && err.status === 401)) setError((err as Error).message);
    }
  }

  async function signOut() {
    try {
      await request("/api/organizer-accounts/sign-out", {});
      setSignedIn(false);
      router.replace("/");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  if (signedIn)
    return (
      <>
        {error && (
          <p role="alert" className="wrap py-2 text-red-800!">
            {error}
          </p>
        )}
        {children(() => void signOut())}
      </>
    );
  return (
    <main className="wrap py-7">
      {error ? (
        <section className="mx-auto max-w-md p-5">
          <p role="alert">{error}</p>
          <button type="button" className="mt-3" onClick={() => void load()}>
            Retry
          </button>
        </section>
      ) : signedIn === false ? (
        <PasswordSignIn onSignedIn={() => void load()} />
      ) : (
        <p role="status">Checking organizer access…</p>
      )}
    </main>
  );
}
