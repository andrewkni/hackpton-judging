import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../../lib/api";
import type { Attempt, Outcome, Progress } from "../../judge/BatchForm";

type Ballot = Pick<Progress, "outcomes" | "ranking"> & { notes: string };
type Correction = {
  organizer: string;
  corrected_at: string;
  reason: string;
  before: Ballot;
  after: Ballot;
};
type Details = Attempt &
  Ballot & {
    judge_name: string;
    state: "active" | "submitted" | "abandoned";
    assigned_at: string;
    history: Correction[];
    points: (number | null)[];
    prior_absence: boolean[];
  };

function describe(ballot: Ballot, index: number) {
  if (ballot.outcomes[index] === "absent") return "Absent";
  const place = ballot.ranking.indexOf(index + 1);
  return place < 0 ? "Evaluated (0 pts)" : `#${place + 1} (${3 - place} pts)`;
}

function changes(batch: Details, before: Ballot, after: Ballot) {
  const lines = batch.projects.flatMap((project, i) => {
    const from = describe(before, i);
    const to = describe(after, i);
    return from === to ? [] : [`${project.name} · ${from} → ${to}`];
  });
  if (before.notes !== after.notes) lines.push(`Notes · ${before.notes || "None"} → ${after.notes || "None"}`);
  return lines;
}

function Changes({ lines }: { lines: string[] }) {
  return (
    <ul className="list-disc space-y-1 pl-5 text-sm whitespace-pre-wrap wrap-anywhere">
      {lines.map((line, i) => (
        <li key={i}>{line}</li>
      ))}
    </ul>
  );
}

export default function BatchDetails({
  path,
  onClose,
  onSaved,
}: {
  path: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [batch, setBatch] = useState<Details>();
  const [draft, setDraft] = useState<Ballot>();
  const [reason, setReason] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    dialog.current?.showModal();
    let active = true;
    api<Details>(path)
      .then((result) => {
        if (active) setBatch(result);
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, [path, reload]);

  function cancel() {
    setDraft(undefined);
    setConfirming(false);
    setReason("");
    setError("");
    if (conflict) {
      setConflict(false);
      setBatch(undefined);
      setReload((n) => n + 1);
    }
  }

  async function save() {
    if (!batch || !draft || saving) return;
    setSaving(true);
    setError("");
    try {
      const saved = await api<Details>(path, { ...draft, version: batch.version, reason }, "PATCH");
      setBatch(saved);
      cancel();
      onSaved();
    } catch (err) {
      setError((err as Error).message);
      setConflict(err instanceof ApiError && err.status === 409);
    } finally {
      setSaving(false);
    }
  }

  function changeOutcome(index: number, outcome: Outcome) {
    if (!draft) return;
    const outcomes = [...draft.outcomes];
    outcomes[index] = outcome;
    setDraft({ ...draft, outcomes, ranking: draft.ranking.filter((id) => outcomes[id - 1] === "evaluated") });
  }

  function rank(position: number, place: number) {
    if (!draft) return;
    // Move the project to the chosen place and shift the remaining ranks.
    const ranking = draft.ranking.filter((id) => id !== position);
    if (place) ranking.splice(place - 1, 0, position);
    setDraft({ ...draft, ranking: ranking.slice(0, 3) });
  }

  const ballot = draft ?? batch;
  const required = Math.min(3, ballot?.outcomes.filter((value) => value === "evaluated").length ?? 0);
  const lines = batch && draft ? changes(batch, batch, draft) : [];
  return (
    <dialog
      ref={dialog}
      aria-labelledby="log-title"
      className="w-[min(740px,96vw)]! max-h-[90dvh] overflow-y-auto overscroll-contain p-4! sm:p-6!"
      onCancel={(event) => {
        event.preventDefault();
        if (saving) return;
        if (draft) cancel();
        else onClose();
      }}
    >
      <h2 id="log-title">{batch ? `${batch.judge_name} · Batch #${batch.batch_number}` : "Batch details"}</h2>
      {!batch && !error && <p role="status">Loading batch…</p>}
      {batch && ballot && (
        <>
          <p className="mt-1">
            {batch.submitted_at ? "Submitted" : batch.state === "abandoned" ? "Abandoned · Assigned" : "Assigned"} ·{" "}
            {new Date(batch.submitted_at ?? batch.assigned_at).toLocaleString()}
          </p>
          {confirming ? (
            <div className="mt-4 grid gap-3">
              <h3 className="font-semibold">Review changes</h3>
              <Changes lines={lines} />
              {reason.trim() && <p className="wrap-anywhere">Reason · {reason}</p>}
              <p>Saving updates the review counts and finalist standings immediately.</p>
            </div>
          ) : (
            <>
              <div className="my-4 overflow-x-auto">
                <table className="w-full text-left text-sm [&_td]:px-2! [&_td]:py-2! [&_th]:px-2! [&_th]:py-2!">
                  <thead>
                    <tr>
                      <th>Project</th>
                      <th>Table</th>
                      <th>Outcome</th>
                      <th>Rank</th>
                      <th>Points</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batch.projects.map((project, i) => {
                      const place = ballot.ranking.indexOf(i + 1) + 1;
                      const outcome = ballot.outcomes[i];
                      const absencePoints =
                        batch.outcomes[i] === "absent" ? batch.points[i] : batch.prior_absence[i] ? 0 : null;
                      return (
                        <tr key={i}>
                          <td className="min-w-32 whitespace-normal! wrap-anywhere font-semibold">{project.name}</td>
                          <td>{project.table ?? "—"}</td>
                          <td>
                            {draft ? (
                              <select
                                aria-label={`Outcome for ${project.name}`}
                                value={outcome ?? ""}
                                onChange={(e) => changeOutcome(i, e.target.value as Outcome)}
                              >
                                <option value="evaluated">Evaluated</option>
                                <option value="absent">Absent</option>
                              </select>
                            ) : outcome === "evaluated" ? (
                              "Evaluated"
                            ) : outcome === "absent" ? (
                              "Absent"
                            ) : (
                              "Pending"
                            )}
                          </td>
                          <td>
                            {draft && outcome === "evaluated" ? (
                              <select
                                aria-label={`Rank for ${project.name}`}
                                value={place}
                                onChange={(e) => rank(i + 1, Number(e.target.value))}
                              >
                                <option value={0}>—</option>
                                {[1, 2, 3]
                                  .filter((n) => n <= required && n <= draft.ranking.length + 1)
                                  .map((n) => (
                                    <option key={n} value={n}>
                                      #{n}
                                    </option>
                                  ))}
                              </select>
                            ) : place ? (
                              `#${place}`
                            ) : (
                              "—"
                            )}
                          </td>
                          <td>
                            {draft
                              ? outcome === "absent"
                                ? (absencePoints ?? "—")
                                : place
                                  ? 4 - place
                                  : 0
                              : (batch.points[i] ?? "—")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {draft ? (
                <div className="grid gap-3">
                  <p>
                    Moving a project shifts the other ranks. {draft.ranking.length} of {required} places filled.
                  </p>
                  <label>
                    Notes (optional)
                    <textarea
                      className="w-full"
                      rows={3}
                      maxLength={2000}
                      value={draft.notes}
                      onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
                    />
                  </label>
                  <label>
                    Reason for correction (optional)
                    <input maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
                  </label>
                </div>
              ) : (
                <>
                  <h3 className="font-semibold">Notes</h3>
                  <p className="whitespace-pre-wrap wrap-anywhere">{batch.notes || "No notes"}</p>
                  {!!batch.history.length && (
                    <details className="mt-4 border-t border-slate-200 pt-3">
                      <summary className="cursor-pointer font-semibold">
                        Correction history ({batch.history.length})
                      </summary>
                      {batch.history.map((change, i) => (
                        <div className="mt-3 grid gap-1" key={i}>
                          <p>
                            {change.organizer} · {new Date(change.corrected_at).toLocaleString()}
                          </p>
                          <Changes lines={changes(batch, change.before, change.after)} />
                          {change.reason && <p className="wrap-anywhere">Reason · {change.reason}</p>}
                        </div>
                      ))}
                    </details>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
      {error && (
        <p role="alert" className="mt-3 text-red-800!">
          {error}
        </p>
      )}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        {!draft ? (
          <>
            <button type="button" onClick={onClose}>
              Close
            </button>
            {batch?.state === "submitted" && (
              <button
                type="button"
                className="primary"
                onClick={() => setDraft({ notes: batch.notes, ranking: batch.ranking, outcomes: batch.outcomes })}
              >
                Edit batch
              </button>
            )}
          </>
        ) : (
          <>
            <button type="button" disabled={saving} onClick={cancel}>
              {conflict ? "Discard and reload" : "Cancel"}
            </button>
            {confirming && (
              <button type="button" disabled={saving} onClick={() => setConfirming(false)}>
                Back to edit
              </button>
            )}
            {confirming ? (
              <button type="button" className="primary" disabled={saving || conflict} onClick={save}>
                {saving ? "Saving…" : "Save changes"}
              </button>
            ) : (
              <button
                type="button"
                className="primary"
                disabled={conflict || !lines.length || draft.ranking.length !== required}
                onClick={() => setConfirming(true)}
              >
                Review changes
              </button>
            )}
          </>
        )}
      </div>
    </dialog>
  );
}
