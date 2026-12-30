import { useId, useState } from "react";

export type Outcome = "evaluated" | "absent" | null;
export type Project = { name: string; table: number | null; room: string | null; sample: boolean };
export type Progress = { outcomes: Outcome[]; ranking: number[]; version: number };
export type Attempt = Progress & { projects: Project[]; submitted_at: string | null; batch_number?: number };

export function UnsavedNotes({ value, dismiss }: { value?: string; dismiss: () => void }) {
  if (!value) return null;
  return (
    <section className="space-y-2 p-4" role="alert">
      <p>These notes couldn’t be saved. Copy any text you want to keep.</p>
      <textarea aria-label="Unsaved notes" className="w-full" readOnly value={value} />
      <button type="button" onClick={dismiss}>
        Dismiss
      </button>
    </section>
  );
}

export default function BatchForm({
  attempt,
  progress,
  editable,
  disabled,
  notes,
  confirmVisits = false,
  submitLabel,
  onSave,
}: {
  attempt: Attempt;
  progress: Progress;
  editable: boolean;
  disabled: boolean;
  notes?: {
    value: string;
    dirty: boolean;
    onChange: (value: string) => void;
    onSave?: () => void;
    autoSave?: boolean;
    saving?: boolean;
    error?: boolean;
  };
  confirmVisits?: boolean;
  submitLabel: string;
  onSave: (progress: Progress, submit?: boolean) => void;
}) {
  const [pendingVisit, setPendingVisit] = useState<{ index: number; outcome: "evaluated" | "absent" }>();
  const notesId = useId();
  const ranked = progress.ranking;
  const evaluated = progress.outcomes.flatMap((outcome, index) => (outcome === "evaluated" ? [index + 1] : []));
  const rankCount = Math.min(3, evaluated.length);
  const finishedVisits = progress.outcomes.every((outcome) => outcome !== null);

  function recordVisit(index: number, outcome: "evaluated" | "absent") {
    if (progress.outcomes[index] === outcome) return;
    if (confirmVisits && (pendingVisit?.index !== index || pendingVisit.outcome !== outcome)) {
      setPendingVisit({ index, outcome });
      return;
    }
    setPendingVisit(undefined);

    const outcomes = progress.outcomes.map((value, i) => (i === index ? outcome : value));
    const ranking = outcome === "absent" ? ranked.filter((id) => id !== index + 1) : ranked;
    onSave({ outcomes, ranking, version: progress.version });
  }

  return (
    <fieldset disabled={!editable} className="grid min-w-0 gap-4">
      <section className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2>Visits</h2>
          {attempt.batch_number !== undefined && (
            <span className="rounded-full bg-slate-100 px-3 py-1 text-sm font-semibold text-slate-700">
              Batch #{attempt.batch_number}
            </span>
          )}
        </div>
        {confirmVisits && (
          <div className="mt-2 space-y-1 rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
            <p className="text-amber-950!">
              <strong>Click Evaluated after every hacker presentation.</strong> Double-check your selection. Saved visit
              outcomes are final.
            </p>
            <p className="text-amber-950!">
              If someone is already judging your assigned team, wait or visit another team in your batch. Do not mark
              the team absent. They may be meeting with a sponsor judge.
            </p>
          </div>
        )}
        <ul className="mt-2 divide-y divide-slate-200">
          {attempt.projects.map((project, index) => (
            <li key={index} className="py-3">
              <div>
                <strong>{project.name}</strong>
                <p>{project.sample ? `Sample location ${index + 1}` : `Table ${project.table} · ${project.room}`}</p>
              </div>
              {confirmVisits && progress.outcomes[index] !== null ? (
                <p
                  className="mt-2 inline-flex items-center gap-2 rounded-md bg-slate-100 px-3 py-2 font-semibold text-slate-800!"
                  role="status"
                >
                  <span aria-hidden="true">✓</span>
                  {progress.outcomes[index] === "evaluated" ? "Evaluated" : "Absent"}
                </p>
              ) : (
                <div className="mt-2">
                  <div className="flex gap-2">
                    {confirmVisits && pendingVisit?.index === index ? (
                      <>
                        <button
                          type="button"
                          disabled={disabled}
                          aria-label={`Confirm ${pendingVisit.outcome} · ${project.name}`}
                          className={
                            pendingVisit.outcome === "evaluated"
                              ? "primary"
                              : "border-red-300! bg-red-50! text-red-800! hover:border-red-500!"
                          }
                          onClick={() => recordVisit(index, pendingVisit.outcome)}
                        >
                          Confirm {pendingVisit.outcome}
                        </button>
                        <button
                          type="button"
                          disabled={disabled}
                          aria-label={`Cancel confirmation · ${project.name}`}
                          onClick={() => setPendingVisit(undefined)}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      (["evaluated", "absent"] as const).map((outcome) => (
                        <button
                          type="button"
                          disabled={disabled}
                          key={outcome}
                          aria-label={`${outcome === "evaluated" ? "Evaluated" : "Absent"} · ${project.name}`}
                          aria-pressed={progress.outcomes[index] === outcome}
                          className={progress.outcomes[index] === outcome ? "primary" : ""}
                          onClick={() => recordVisit(index, outcome)}
                        >
                          {outcome === "evaluated" ? "Evaluated" : "Absent"}
                        </button>
                      ))
                    )}
                  </div>
                  {confirmVisits && pendingVisit?.index === index && (
                    <p className="mt-2 text-sm font-medium text-slate-700!" role="status">
                      {pendingVisit.outcome === "absent"
                        ? "Only confirm if the team is absent, not busy presenting. The first absence is excused. Each later absence counts as a review worth 0 points."
                        : "Confirm this evaluation. Saved visit outcomes are final."}
                    </p>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>

      {notes && (
        <section className="p-4">
          <label htmlFor={notesId}>Notes (optional)</label>
          <textarea
            id={notesId}
            className="mt-1.5 w-full"
            rows={2}
            maxLength={2000}
            value={notes.value}
            disabled={disabled && !notes.saving}
            onChange={(event) => notes.onChange(event.target.value)}
          />
          {notes.autoSave ? (
            <p className="mt-2 text-sm text-slate-600" role="status" aria-live="polite">
              {notes.error
                ? "Notes could not be saved."
                : notes.saving || notes.dirty
                  ? "Saving notes…"
                  : "Notes saved"}
            </p>
          ) : (
            <button
              type="button"
              className="mt-2"
              disabled={disabled || !notes.dirty}
              onClick={() => (notes.onSave ? notes.onSave() : onSave(progress))}
            >
              Save notes
            </button>
          )}
        </section>
      )}

      <section className="p-4">
        <h2>Ranking</h2>
        {!finishedVisits ? (
          <p className="mt-2">Mark every visit before ranking.</p>
        ) : (
          <p className="mt-2">
            {rankCount
              ? `Rank your top ${rankCount} evaluated ${rankCount === 1 ? "project" : "projects"}.`
              : "All projects were marked absent. You can submit without a ranking."}
          </p>
        )}
        <div className="mt-3 grid gap-3">
          {Array.from({ length: finishedVisits ? rankCount : 0 }, (_, index) => (
            <label key={index}>
              Place {index + 1}
              <select
                value={ranked[index] ?? ""}
                disabled={disabled || index > ranked.length}
                onChange={(event) => {
                  const selected = Number(event.target.value);
                  const ranking = [...ranked];
                  if (selected) ranking[index] = selected;
                  else ranking.splice(index);
                  onSave({ outcomes: progress.outcomes, ranking, version: progress.version });
                }}
              >
                <option value="">Choose a project</option>
                {evaluated
                  .filter((id) => id === ranked[index] || !ranked.includes(id))
                  .map((id) => (
                    <option key={id} value={id}>
                      {attempt.projects[id - 1].name}
                    </option>
                  ))}
              </select>
            </label>
          ))}
        </div>
        {editable && (
          <button
            type="button"
            className="primary mt-4 w-full"
            disabled={disabled || !finishedVisits || ranked.length !== rankCount}
            onClick={() => onSave({ outcomes: progress.outcomes, ranking: ranked, version: progress.version }, true)}
          >
            {submitLabel}
          </button>
        )}
      </section>
    </fieldset>
  );
}
