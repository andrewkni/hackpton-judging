import { pollWhileVisible } from "../../../lib/polling";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type Named } from "../../../lib/api";
import TrashButton from "./TrashButton";

type JudgeDetails = {
  email: string | null;
  building_id: string | null;
  checked_in: boolean;
  name: string;
};
type Judge = JudgeDetails & {
  id: string;
  personal_code?: string | null;
};

type Props = {
  base: string;
  eventId: string;
  buildings: Named[];
  hasMappedTables: boolean;
  editable: boolean;
  live: boolean;
};
function downloadCodes(entries: string[][]) {
  const rows = [["Judge name", "Personal code"], ...entries];
  const csv = rows
    .map((row) =>
      row
        .map((value) => {
          const safeValue = /^[\t\r\n]|^\s*[=+@-]/u.test(value) ? "'" + value : value;
          return '"' + safeValue.replaceAll('"', '""') + '"';
        })
        .join(","),
    )
    .join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "judge-codes.csv";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const maxCsvMb = 50;
export default function Judges({ base, eventId, buildings, hasMappedTables, editable, live }: Props) {
  const canIssueCodes = editable || live;
  const columns =
    "grid gap-3 md:gap-2 " +
    (canIssueCodes
      ? "md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_minmax(0,.85fr)_5rem_11.25rem]"
      : editable
        ? "md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_minmax(0,.85fr)_5rem_2rem]"
        : "md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_minmax(0,.85fr)_5rem]");
  const [judges, setJudges] = useState<Judge[]>([]);
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [importError, setImportError] = useState("");
  const importDialog = useRef<HTMLDialogElement>(null);
  const codeDialog = useRef<HTMLDialogElement>(null);
  const [codeJudge, setCodeJudge] = useState<Judge>();
  const [codeError, setCodeError] = useState("");
  const [drafts, setDrafts] = useState<Record<string, Partial<JudgeDetails>>>({});
  const [pending, setPending] = useState(0);
  const saveQueue = useRef(Promise.resolve());

  useEffect(() => {
    if (busy || pending) return;
    let active = true;
    const stop = pollWhileVisible(
      () =>
        api<Judge[]>(base + "/judges")
          .then((result) => {
            if (active) {
              setJudges(result);
              setLoadError("");
            }
          })
          .catch((err) => {
            if (active) setLoadError(err.message);
          })
          .finally(() => {
            if (active) setLoading(false);
          }),
      5000,
    );
    return () => {
      active = false;
      stop();
    };
  }, [base, busy, pending]);

  async function importCsv(file: File) {
    setNotice("");
    setImportError("");
    if (file.size > maxCsvMb * 1024 * 1024) {
      setImportError(`Judge CSV files must be ${maxCsvMb} MB or smaller.`);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await saveQueue.current;
      const body = new FormData();
      body.append("file", file);
      const result = await api<{ imported: number; skipped: number }>(base + "/judges/import", body);
      setJudges(await api<Judge[]>(base + "/judges"));
      importDialog.current?.close();
      setNotice(`Added ${result.imported} judges. ${result.skipped} rows with existing or repeated emails skipped.`);
    } catch (err) {
      setImportError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function addJudge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const judge = await api<Judge>(base + "/judges", {
        name: fields.get("name"),
        email: fields.get("email") || null,
        building_id: fields.get("building_id") || null,
        checked_in: fields.has("checked_in"),
      });
      setJudges((previous) => (live ? [judge, ...previous] : [...previous, judge]));
      setAdding(false);
      setNotice(`Added ${judge.name}.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function edit<K extends keyof JudgeDetails>(id: string, field: K, value: JudgeDetails[K]) {
    setDrafts((previous) => ({ ...previous, [id]: { ...previous[id], [field]: value } }));
  }

  function clearDraft<K extends keyof JudgeDetails>(id: string, field: K, value: JudgeDetails[K]) {
    setDrafts((previous) => {
      if (previous[id]?.[field] !== value) return previous;
      const next = { ...previous, [id]: { ...previous[id] } };
      delete next[id][field];
      if (!Object.keys(next[id]).length) delete next[id];
      return next;
    });
  }

  function saveField<K extends keyof JudgeDetails>(judge: Judge, field: K, value: JudgeDetails[K]) {
    edit(judge.id, field, value);
    setPending((count) => count + 1);
    setError("");
    saveQueue.current = saveQueue.current.then(async () => {
      try {
        const saved = await api<Judge>(base + "/judges/" + judge.id, { [field]: value }, "PATCH");
        setJudges((previous) => previous.map((row) => (row.id === saved.id ? { ...row, ...saved } : row)));
        clearDraft(judge.id, field, value);
      } catch (err) {
        setError(`Could not save ${judge.name}: ${(err as Error).message}`);
        if (field === "checked_in" || field === "building_id") clearDraft(judge.id, field, value);
      } finally {
        setPending((count) => count - 1);
      }
    });
  }

  function mergeRoster(updated: Judge[]) {
    setJudges((previous) => {
      const byId = new Map(previous.map((judge) => [judge.id, judge]));
      return updated.map((judge) => ({ ...byId.get(judge.id), ...judge }));
    });
  }

  async function checkInAll() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const updated = await api<Judge[]>(base + "/judges/check-in-all", {});
      mergeRoster(updated);
      setNotice(`All ${updated.length} judges are checked in.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function assignBuildings() {
    if (
      judges.some((judge) => {
        const edited = drafts[judge.id];
        return (
          !!(judge.checked_in && judge.building_id) ||
          !!((edited?.checked_in ?? judge.checked_in) && (edited?.building_id ?? judge.building_id))
        );
      }) &&
      !window.confirm("Reassign buildings for all checked-in judges?")
    )
      return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const updated = await api<Judge[]>(base + "/judges/assign-buildings", {});
      mergeRoster(updated);
      setNotice("Assigned buildings to checked-in judges.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteJudges(judge?: Judge) {
    const message = judge
      ? `Delete “${judge.name}” from the roster?`
      : "Delete all judges from this event? Their check-ins and building assignments will be removed.";
    if (!window.confirm(message)) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const path = base + "/judges" + (judge ? "/" + judge.id : "");
      await api(path, undefined, "DELETE");
      if (judge) {
        setJudges((previous) => previous.filter((row) => row.id !== judge.id));
        setDrafts((previous) => {
          const next = { ...previous };
          delete next[judge.id];
          return next;
        });
      } else {
        setJudges([]);
        setDrafts({});
      }
      setNotice(judge ? `Deleted ${judge.name}.` : "Deleted all judges from this event.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function issueCode() {
    if (!codeJudge) return;
    setBusy(true);
    setCodeError("");
    try {
      await saveQueue.current;
      const issued = await api<{ code: string }>(base + "/judges/" + codeJudge.id + "/access-code", {});
      setJudges((previous) =>
        previous.map((judge) => (judge.id === codeJudge.id ? { ...judge, personal_code: issued.code } : judge)),
      );
      codeDialog.current?.close();
    } catch (err) {
      setCodeError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function generateCodes() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const result = await api<{ skipped: number }>(base + "/judges/access-codes/generate", {});
      const updated = await api<Judge[]>(base + "/judges");
      setJudges(updated);
      if (result.skipped === updated.length) {
        setNotice("No new codes were needed. Judges already have a code.");
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function exportCodes() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const updated = await api<Judge[]>(base + "/judges");
      setJudges(updated);
      const entries = updated.flatMap((judge) => (judge.personal_code ? [[judge.name, judge.personal_code]] : []));
      if (entries.length) downloadCodes(entries);
      else setNotice("There are no codes to download. Generate codes first.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function judgeFields(judge?: Judge) {
    const details = judge && { ...judge, ...drafts[judge.id] };
    return (
      <fieldset
        disabled={busy}
        className={columns + " judge-row min-w-0 items-center border-t border-slate-200 px-4 py-3"}
      >
        <label>
          <span className="md:sr-only">Name</span>
          <input
            name="name"
            value={details?.name}
            required
            maxLength={100}
            placeholder="Judge name"
            readOnly={!!judge && !editable}
            onChange={(event) => judge && edit(judge.id, "name", event.target.value)}
            onBlur={(event) => {
              if (judge && drafts[judge.id]?.name !== undefined) saveField(judge, "name", event.target.value);
            }}
            onKeyDown={(event) => {
              if (judge && event.key === "Enter") event.currentTarget.blur();
            }}
          />
        </label>
        <label>
          <span className="md:sr-only">Email</span>
          <input
            name="email"
            type="email"
            value={details ? (details.email ?? "") : undefined}
            placeholder="Optional"
            readOnly={!!judge && !editable}
            onChange={(event) => judge && edit(judge.id, "email", event.target.value || null)}
            onBlur={(event) => {
              if (judge && drafts[judge.id]?.email !== undefined) saveField(judge, "email", event.target.value || null);
            }}
            onKeyDown={(event) => {
              if (judge && event.key === "Enter") event.currentTarget.blur();
            }}
          />
        </label>
        <label>
          <span className="md:sr-only">Building</span>
          <select
            name="building_id"
            value={details ? (details.building_id ?? "") : undefined}
            disabled={!editable && !live}
            defaultValue={judge ? undefined : ""}
            onChange={(event) => judge && saveField(judge, "building_id", event.target.value || null)}
          >
            <option value="" disabled={live && details?.checked_in}>
              Unassigned
            </option>
            {buildings.map((building) => (
              <option key={building.id} value={building.id}>
                {building.name}
              </option>
            ))}
          </select>
        </label>
        <label
          className="flex min-h-11 items-center gap-2 md:justify-center"
          title={!judge?.personal_code ? "Issue a personal code first" : undefined}
        >
          <input
            name="checked_in"
            type="checkbox"
            checked={details?.checked_in}
            disabled={
              !judge?.personal_code ||
              (!editable && !(live && (details?.checked_in || details?.building_id)))
            }
            onChange={(event) => judge && saveField(judge, "checked_in", event.target.checked)}
            className="max-h-5 min-h-0! w-5! accent-orange-600"
          />
          <span className="md:sr-only">Checked in</span>
        </label>
        {judge && (editable || canIssueCodes) && (
          <div className="flex min-w-0 flex-wrap items-center justify-between gap-1 md:flex-nowrap">
            {canIssueCodes && judge.personal_code && (
              <code
                aria-label="Personal code"
                className="select-all whitespace-nowrap font-mono text-sm font-semibold md:text-[13px]"
              >
                {judge.personal_code}
              </code>
            )}
            <div className="ml-auto flex shrink-0 items-center gap-1">
              {canIssueCodes && (
                <button
                  type="button"
                  className="judge-code-action"
                  aria-label={`${judge.personal_code ? "Replace" : "Issue"} code for ${judge.name}`}
                  title={judge.personal_code ? "Replace personal code" : "Issue personal code"}
                  onClick={() => {
                    setCodeJudge(judge);
                    setCodeError("");
                    codeDialog.current?.showModal();
                  }}
                >
                  {judge.personal_code ? <span aria-hidden="true">↻</span> : "Code"}
                </button>
              )}
              {editable && (
                <TrashButton
                  label={`Delete ${judge.name}`}
                  title="Delete judge"
                  onClick={() => void deleteJudges(judge)}
                />
              )}
            </div>
          </div>
        )}
        {!judge && (
          <div className="flex items-center gap-2 md:col-span-full">
            <button type="submit">Add judge</button>
            <TrashButton
              label="Cancel adding judge"
              title="Cancel new judge"
              disabled={busy}
              onClick={() => setAdding(false)}
            />
          </div>
        )}
      </fieldset>
    );
  }

  const displayedCheckIns = judges.filter((judge) => drafts[judge.id]?.checked_in ?? judge.checked_in).length;
  let assignHint = "";
  if (!hasMappedTables) assignHint = "Map tables in step 2 to enable auto-assignment.";
  else if (!displayedCheckIns) assignHint = "Check in at least one judge first.";

  return (
    <section className="judge-panel">
      <div>
        <div className="grid gap-2 p-4 md:px-4 md:py-3">
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-0.5">
            <h2>Judges &amp; check-in</h2>
            <p className="tabular-nums">
              {loading ? "Loading judge roster…" : `${displayedCheckIns} of ${judges.length} checked in`}
            </p>
            <p className="max-sm:basis-full sm:ml-auto">
              Event ID <strong className="font-mono">{eventId}</strong>
            </p>
            {editable && (
              <p className="sr-only" role="status">
                {pending > 0 ? "Saving changes…" : !loading && "Edits save automatically"}
              </p>
            )}
          </div>
          {live && (
            <p className="text-sm">Live judging · Finish active batches before moving or checking out judges.</p>
          )}
          {(editable || canIssueCodes) && (
            <div className="grid gap-1">
              <div className="judge-toolbar flex flex-wrap gap-1.5">
                {canIssueCodes && (
                  <button
                    type="button"
                    disabled={busy || loading || !judges.length}
                    onClick={() => void generateCodes()}
                  >
                    Generate personal codes
                  </button>
                )}
                {canIssueCodes && (
                  <button
                    type="button"
                    disabled={busy || loading || !judges.some((judge) => judge.personal_code)}
                    onClick={() => void exportCodes()}
                  >
                    Download codes CSV
                  </button>
                )}
                {editable && (
                  <>
                    <button
                      type="button"
                      disabled={busy || loading || displayedCheckIns === judges.length}
                      onClick={() => void checkInAll()}
                    >
                      Check in all
                    </button>
                    <button
                      type="button"
                      disabled={busy || loading || !!assignHint}
                      aria-describedby={!loading && assignHint ? "assign-building-hint" : undefined}
                      onClick={() => void assignBuildings()}
                    >
                      Auto-assign buildings
                    </button>
                  </>
                )}
                {(editable || live) && !adding && (
                  <button type="button" disabled={busy || loading} onClick={() => setAdding((value) => !value)}>
                    + Add judge
                  </button>
                )}
                {editable && (
                  <>
                    <button
                      type="button"
                      disabled={busy || loading}
                      onClick={() => {
                        setImportError("");
                        importDialog.current?.showModal();
                      }}
                    >
                      Import judge CSV
                    </button>
                    <button
                      type="button"
                      className="border-red-200! text-red-700 hover:bg-red-50"
                      disabled={busy || loading || !judges.length}
                      onClick={() => void deleteJudges()}
                    >
                      Delete all judges
                    </button>
                  </>
                )}
              </div>
              {editable && !loading && assignHint && <p id="assign-building-hint">{assignHint}</p>}
            </div>
          )}
        </div>
        {editable && (
          <dialog
            ref={importDialog}
            aria-labelledby="judge-import-title"
            onCancel={(event) => {
              if (busy) event.preventDefault();
            }}
          >
            <div className="grid gap-3">
              <h2 id="judge-import-title">Import judge CSV</h2>
              <p>Import reads Name and Email. Existing emails are skipped. Rows without email are added each time.</p>
              <input
                aria-label="Judge CSV file"
                className="w-full"
                type="file"
                accept=".csv,text/csv"
                disabled={busy}
                onChange={(event) => {
                  const file = event.currentTarget.files?.[0];
                  event.currentTarget.value = "";
                  if (file) void importCsv(file);
                }}
              />
              {busy && <p role="status">Importing judges…</p>}
              {importError && (
                <p role="alert" className="text-red-800">
                  {importError}
                </p>
              )}
              <button
                type="button"
                className="justify-self-end"
                disabled={busy}
                onClick={() => importDialog.current?.close()}
              >
                Close
              </button>
            </div>
          </dialog>
        )}
        {canIssueCodes && (
          <dialog
            ref={codeDialog}
            aria-labelledby="judge-code-title"
            onCancel={(event) => {
              if (busy) event.preventDefault();
            }}
            onClose={() => {
              setCodeJudge(undefined);
              setCodeError("");
            }}
          >
            <div className="grid gap-3">
              <h2 id="judge-code-title">{codeJudge?.name} · Judge access</h2>
              <p>Issuing a code signs this judge out on any previous device and replaces any unused code.</p>
              {codeError && (
                <p role="alert" className="text-red-800!">
                  {codeError}
                </p>
              )}
              <div className="flex justify-end gap-2">
                <button type="button" disabled={busy} onClick={() => codeDialog.current?.close()}>
                  Close
                </button>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || !codeJudge}
                  onClick={() => void issueCode()}
                >
                  {busy ? "Issuing…" : "Issue personal code"}
                </button>
              </div>
            </div>
          </dialog>
        )}
        {loadError && <p role="alert">{loadError}</p>}
        {error && (
          <p role="alert" className="px-4 pb-2 text-red-800">
            {error}
          </p>
        )}
        {notice && (
          <p role="status" className="px-4 pb-2 text-green-800">
            {notice}
          </p>
        )}
        {!loading && !judges.length && !adding && <p className="border-t border-slate-200 p-4">No judges added yet.</p>}
      </div>
      {(judges.length > 0 || adding) && (
        <div className="judge-roster" role="region" aria-label="Judge roster" tabIndex={0}>
          <div
            className={
              columns +
              " sticky top-0 z-10 hidden border-y border-slate-200 bg-slate-50 px-4 py-1.5 text-sm font-semibold md:grid"
            }
            aria-hidden="true"
          >
            <span>Name</span>
            <span>Email</span>
            <span>Building</span>
            <span className="whitespace-nowrap text-center">Checked in</span>
            {canIssueCodes && <span>Personal code</span>}
          </div>
          {adding && <form onSubmit={(event) => void addJudge(event)}>{judgeFields()}</form>}
          {judges.map((judge) => (
            <div key={judge.id}>{judgeFields(judge)}</div>
          ))}
        </div>
      )}
    </section>
  );
}
