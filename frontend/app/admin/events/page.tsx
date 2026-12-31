"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api, type JudgingEvent } from "../../../lib/api";

export default function Events() {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [events, setEvents] = useState<JudgingEvent[]>();
  const [removing, setRemoving] = useState<JudgingEvent>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    api<JudgingEvent[]>("?include_archived=true")
      .then((list) => {
        if (active) setEvents(list);
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, [retry]);

  function openEvent(id: string) {
    localStorage.setItem("event", id);
    router.push("/admin/setup");
  }

  function promptFor(event?: JudgingEvent) {
    setError("");
    setRemoving(event);
    dialog.current?.showModal();
    requestAnimationFrame(() => dialog.current?.querySelector("input")?.focus());
  }

  function forgetSelection(id: string) {
    if (localStorage.getItem("event") === id) localStorage.removeItem("event");
  }

  async function toggleArchive(event: JudgingEvent) {
    setBusy(true);
    setError("");
    try {
      const updated = await api<JudgingEvent>("/" + event.id + "/archive", { archived: !event.archived }, "PATCH");
      if (updated.archived) forgetSelection(event.id);
      setEvents((list) => list?.map((item) => (item.id === updated.id ? updated : item)));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("name") ?? "").trim();
    if (busy || !name || (removing && name !== removing.name)) {
      setError(removing ? "Enter the exact event name to delete it." : "Enter an event name.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (removing) {
        await api("/" + removing.id, undefined, "DELETE");
        forgetSelection(removing.id);
        setEvents((list) => list?.filter((item) => item.id !== removing.id));
      } else {
        const created = await api<JudgingEvent>("", { name });
        openEvent(created.id);
      }
      dialog.current?.close();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="admin-page wrap relative z-10 py-7">
      <div className="mb-5 flex items-center justify-between gap-3">
        <h1>Events</h1>
        <button className="primary" disabled={busy || !events} onClick={() => promptFor()}>
          + New event
        </button>
      </div>
      {error && !dialog.current?.open && (
        <p role="alert" className="mb-3 text-red-800!">
          {error}
        </p>
      )}
      {!events &&
        (error ? (
          <button
            onClick={() => {
              setError("");
              setRetry((n) => n + 1);
            }}
          >
            Retry
          </button>
        ) : (
          <p role="status">Loading events…</p>
        ))}
      {events &&
        [false, true].map((archived) => {
          const list = events.filter((item) => item.archived === archived);
          if (archived && !list.length) return null;
          return (
            <section key={String(archived)} className="mb-5">
              <h2 className="bg-slate-50 px-5 py-3">
                {archived ? "Archived" : "Your events"} ({list.length})
              </h2>
              {!list.length && (
                <p className="p-5">
                  {events.length ? "All events are archived." : "Create your first event to start setting up judging."}
                </p>
              )}
              {list.map((event) => (
                <div
                  key={event.id}
                  role="group"
                  aria-labelledby={`event-name-${event.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-3"
                >
                  <div className="min-w-0 wrap-anywhere">
                    <h3 id={`event-name-${event.id}`} className="font-bold">
                      {event.name}
                    </h3>
                    <p className="mt-1">
                      <span
                        className={
                          event.status === "live"
                            ? "event-status-live font-bold uppercase tracking-wide"
                            : event.status === "closed"
                              ? "event-status-closed font-semibold"
                              : ""
                        }
                      >
                        {event.status === "live" ? "LIVE" : event.status === "closed" ? "Concluded" : "In Progress"}
                      </span>
                    </p>
                  </div>
                  <div className="flex min-w-0 flex-col items-start gap-1 max-sm:basis-full sm:items-end">
                    <p className="text-sm text-slate-600">
                      Event ID <strong className="font-mono">{event.join_code}</strong>
                    </p>
                    <div className="flex flex-wrap gap-2 sm:justify-end">
                      {!archived && (
                        <button disabled={busy} onClick={() => openEvent(event.id)}>
                          Open
                        </button>
                      )}
                      <span
                        title={event.status === "live" ? "End judging first" : undefined}
                        className={event.status === "live" ? "inline-flex cursor-help" : undefined}
                      >
                        <button disabled={busy || event.status === "live"} onClick={() => void toggleArchive(event)}>
                          {archived ? "Restore" : "Archive"}
                        </button>
                      </span>
                      <span
                        title={event.status === "live" ? "End judging first" : undefined}
                        className={event.status === "live" ? "inline-flex cursor-help" : undefined}
                      >
                        <button
                          disabled={busy || event.status === "live"}
                          className="border-red-200! text-red-700 hover:bg-red-50"
                          onClick={() => promptFor(event)}
                        >
                          Delete
                        </button>
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </section>
          );
        })}
      <dialog
        ref={dialog}
        aria-labelledby="event-title"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
        onClose={() => {
          setError("");
          setRemoving(undefined);
          dialog.current?.querySelector("form")?.reset();
        }}
      >
        <form className="grid gap-4" onSubmit={submit}>
          <h2 id="event-title">{removing ? "Delete event?" : "Create event"}</h2>
          {removing && (
            <p className="wrap-anywhere">
              This permanently deletes <strong>{removing.name}</strong> ({removing.join_code}), including all teams,
              judges, scores and history.
            </p>
          )}
          <label>
            {removing ? "Type the event name to confirm" : "Event name"}
            <input required name="name" disabled={busy} maxLength={100} autoComplete="off" />
          </label>
          {error && (
            <p role="alert" className="text-red-800!">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" disabled={busy} onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button disabled={busy} className={removing ? "bg-red-700! text-white!" : "primary"}>
              {removing ? "Delete permanently" : "Create event"}
            </button>
          </div>
        </form>
      </dialog>
    </main>
  );
}
