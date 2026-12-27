import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type Named } from "../../../lib/api";
import TrashButton from "./TrashButton";

type Judge = Named & {
  email: string | null;
  building_id: string | null;
  checked_in: boolean;
};
type JudgeDetails = Omit<Judge, "id">;

type Props = { base: string; buildings: Named[]; hasMappedTables: boolean; editable: boolean };

const maxCsvMb = 50;
export default function Judges({ base, buildings, hasMappedTables, editable }: Props) {
  const columns = "grid gap-3 " + (editable
    ? "md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,1fr)_5.5rem_2rem]"
    : "md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,1fr)_5.5rem]");
  const [judges, setJudges] = useState<Judge[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [importError, setImportError] = useState("");
  const importDialog = useRef<HTMLDialogElement>(null);
  const [drafts, setDrafts] = useState<Record<string, Partial<JudgeDetails>>>({});
  const [pending, setPending] = useState(0);
  const saveQueue = useRef(Promise.resolve());

  useEffect(() => {
    let active = true;
    api<Judge[]>(base + "/judges")
      .then(result => { if (active) setJudges(result); })
      .catch(err => { if (active) setError(err.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [base]);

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
      setJudges(previous => [...previous, judge]);
      setAdding(false);
      setNotice(`Added ${judge.name}.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function edit<K extends keyof JudgeDetails>(id: string, field: K, value: JudgeDetails[K]) {
    setDrafts(previous => ({ ...previous, [id]: { ...previous[id], [field]: value } }));
  }

  function clearDraft<K extends keyof JudgeDetails>(id: string, field: K, value: JudgeDetails[K]) {
    setDrafts(previous => {
      if (previous[id]?.[field] !== value) return previous;
      const next = { ...previous, [id]: { ...previous[id] } };
      delete next[id][field];
      if (!Object.keys(next[id]).length) delete next[id];
      return next;
    });
  }

  function saveField<K extends keyof JudgeDetails>(judge: Judge, field: K, value: JudgeDetails[K]) {
    edit(judge.id, field, value);
    setPending(count => count + 1);
    setError("");
    saveQueue.current = saveQueue.current.then(async () => {
      try {
        const saved = await api<Judge>(base + "/judges/" + judge.id, { [field]: value }, "PATCH");
        setJudges(previous => previous.map(row => row.id === saved.id ? saved : row));
        clearDraft(judge.id, field, value);
      } catch (err) {
        setError(`Could not save ${judge.name}: ${(err as Error).message}`);
        if (field === "checked_in" || field === "building_id") clearDraft(judge.id, field, value);
      } finally {
        setPending(count => count - 1);
      }
    });
  }

  async function checkInAll() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const updated = await api<Judge[]>(base + "/judges/check-in-all", {});
      setJudges(updated);
      setNotice(`All ${updated.length} judges are checked in.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function assignBuildings() {
    if (judges.some(judge => {
      const edited = drafts[judge.id];
      return !!(judge.checked_in && judge.building_id) ||
        !!((edited?.checked_in ?? judge.checked_in) && (edited?.building_id ?? judge.building_id));
    }) &&
        !window.confirm("Reassign buildings for all checked-in judges?")) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const updated = await api<Judge[]>(base + "/judges/assign-buildings", {});
      setJudges(updated);
      setNotice("Assigned buildings to checked-in judges.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteJudges(judge?: Judge) {
    const message = judge ? `Delete “${judge.name}” from the roster?` :
      "Delete all judges from this event? Their check-ins and building assignments will be removed.";
    if (!window.confirm(message)) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await saveQueue.current;
      const path = base + "/judges" + (judge ? "/" + judge.id : "");
      await api(path, undefined, "DELETE");
      if (judge) {
        setJudges(previous => previous.filter(row => row.id !== judge.id));
        setDrafts(previous => {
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

  function judgeFields(judge?: Judge) {
    const details = judge && { ...judge, ...drafts[judge.id] };
    return <fieldset disabled={busy || !editable} className={columns + " judge-row min-w-0 items-center border-t border-slate-200 px-4 py-3" +
      (judge && !details?.email?.trim() ? " bg-yellow-100" : "")}>
        <label><span className="md:sr-only">Name</span>
          <input name="name" value={details?.name} required maxLength={100} placeholder="Judge name"
            onChange={event => judge && edit(judge.id, "name", event.target.value)}
            onBlur={event => {
              if (judge && drafts[judge.id]?.name !== undefined) saveField(judge, "name", event.target.value);
            }}
            onKeyDown={event => { if (judge && event.key === "Enter") event.currentTarget.blur(); }}/>
        </label>
        <label><span className="md:sr-only">Email</span>
          <input name="email" type="email" value={details ? details.email ?? "" : undefined} placeholder="Add email"
            onChange={event => judge && edit(judge.id, "email", event.target.value || null)}
            onBlur={event => {
              if (judge && drafts[judge.id]?.email !== undefined) saveField(judge, "email", event.target.value || null);
            }}
            onKeyDown={event => { if (judge && event.key === "Enter") event.currentTarget.blur(); }}/>
        </label>
        <label><span className="md:sr-only">Building</span>
          <select name="building_id" value={details ? details.building_id ?? "" : undefined}
            defaultValue={judge ? undefined : ""}
            onChange={event => judge && saveField(judge, "building_id", event.target.value || null)}>
            <option value="">Unassigned</option>
            {buildings.map(building => <option key={building.id} value={building.id}>{building.name}</option>)}
          </select>
        </label>
        <label className="flex min-h-11 items-center gap-2 md:justify-center">
          <input name="checked_in" type="checkbox" checked={details?.checked_in}
            onChange={event => judge && saveField(judge, "checked_in", event.target.checked)}
            className="max-h-5 min-h-0! w-5! accent-orange-600"/>
          <span className="md:sr-only">Checked in</span>
        </label>
        {judge && editable && <div className="justify-self-end md:justify-self-center">
          <TrashButton label={`Delete ${judge.name}`} title="Delete judge" onClick={() => void deleteJudges(judge)}/>
        </div>}
        {!judge && <button type="submit" className="md:col-span-full md:justify-self-start">Add judge</button>}
      </fieldset>;
  }

  const displayedCheckIns = judges.filter(judge => drafts[judge.id]?.checked_in ?? judge.checked_in).length;
  const missingEmail = judges.filter(judge => !judge.email?.trim());
  const orderedJudges = [...missingEmail, ...judges.filter(judge => judge.email?.trim())];
  let assignHint = "";
  if (!hasMappedTables) assignHint = "Map tables in step 1 to enable auto-assignment.";
  else if (!displayedCheckIns) assignHint = "Check in at least one judge first.";

  return <section className="judge-panel">
    <div>
    <div className="flex flex-wrap items-start justify-between gap-3 p-4">
      <div>
        <h2>Judges &amp; check-in</h2>
        <p className="tabular-nums">{loading ? "Loading judge roster…" : `${displayedCheckIns} of ${judges.length} checked in · ${missingEmail.length} missing email`}</p>
        {editable && <p className="min-h-5 text-xs" role="status">
          {pending > 0 ? "Saving changes…" : !loading && "Edits save automatically"}
        </p>}
      </div>
      {editable && <div className="grid w-full gap-1 sm:w-auto">
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || loading || displayedCheckIns === judges.length}
            onClick={() => void checkInAll()}>Check in all</button>
          <button type="button" disabled={busy || loading || !!assignHint}
            aria-describedby="assign-building-hint"
            onClick={() => void assignBuildings()}>Auto-assign buildings</button>
          <button type="button" disabled={busy || loading} onClick={() => setAdding(value => !value)}>
            {adding ? "Cancel new judge" : "+ Add judge"}
          </button>
          <button type="button" disabled={busy || loading} onClick={() => {
            setImportError("");
            importDialog.current?.showModal();
          }}>Import judge CSV</button>
          <button type="button" className="border-red-200! text-red-700 hover:bg-red-50"
            disabled={busy || loading || !judges.length} onClick={() => void deleteJudges()}>Delete all judges</button>
        </div>
        {!loading && <p id="assign-building-hint">{assignHint || "Uses the table map from step 1."}</p>}
      </div>}
    </div>
    {editable && <dialog ref={importDialog} aria-labelledby="judge-import-title" onCancel={event => {
      if (busy) event.preventDefault();
    }}>
      <div className="grid gap-3">
        <h2 id="judge-import-title">Import judge CSV</h2>
        <p>Import reads Name and Email. Existing emails are skipped. Rows without email are added each time.</p>
        <input aria-label="Judge CSV file" className="w-full" type="file" accept=".csv,text/csv" disabled={busy} onChange={event => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void importCsv(file);
        }}/>
        {busy && <p role="status">Importing judges…</p>}
        {importError && <p role="alert" className="text-red-800">{importError}</p>}
        <button type="button" className="justify-self-end" disabled={busy}
          onClick={() => importDialog.current?.close()}>Close</button>
      </div>
    </dialog>}
    {error && <p role="alert" className="px-4 pb-4 text-red-800">{error}</p>}
    {notice && <p role="status" className="px-4 pb-4 text-green-800">{notice}</p>}
    {!loading && !judges.length && !adding && <p className="border-t border-slate-200 p-4">No judges added yet.</p>}
    </div>
    {(judges.length > 0 || adding) && <>
      <div className={columns + " judge-roster-heading hidden bg-slate-50 px-4 py-2 text-sm font-semibold md:grid"} aria-hidden="true">
        <span>Name</span><span>Email</span><span>Building</span><span className="text-center">Checked in</span>
      </div>
      <div className="judge-roster" role="region" aria-label="Judge roster" tabIndex={0}>
        {adding && <form onSubmit={event => void addJudge(event)}>{judgeFields()}</form>}
        {orderedJudges.map(judge => <div key={judge.id}>{judgeFields(judge)}</div>)}
      </div>
    </>}
  </section>;
}
