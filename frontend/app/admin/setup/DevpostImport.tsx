import { useRef, useState } from "react";
import { api, type Team } from "../../../lib/api";

type Project = {
  row: number; title: string; url: string; track: string; sponsors: string[]; description: string;
};
type Mapping = Record<string, number | null>;
type Preview = {
  headers: string[]; columns: Mapping; projects: Project[]; errors: string[]; skipped: number;
};
type Choice = { team: string };
type Props = {
  base: string; teams: Team[];

  onSaved: (count: number) => void;
};
const labels = { title: "Project title", url: "Submission URL", track: "Main track",
  sponsor: "Sponsor track", description: "Description", status: "Project status" };
const pageSize = 10;

export default function DevpostImport({ base, teams, onSaved }: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [mapping, setMapping] = useState<Mapping>({});
  const [choices, setChoices] = useState<Choice[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);

  async function inspect(csv: File, columns: Mapping) {
    setFile(csv);
    setBusy(true);
    setError("");
    setPreview(undefined);
    setChoices([]);
    try {
      if (csv.size > 30 * 1024 * 1024) throw new Error("Choose a CSV under 30 MB.");
      const body = new FormData();
      body.append("file", csv);
      body.append("mapping", JSON.stringify(columns));
      const result = await api<Preview>(base + "/devpost/preview", body);
      setChoices(result.projects.map(p => {
        const linked = teams.find(t => t.devpost_url === p.url);
        const possible = teams.some(t => t.project_name.toLowerCase() === p.title.toLowerCase());
        return {
          team: linked?.id ?? (possible ? "" : "new"),
        };
      }));
      setMapping(result.columns);
      setPreview(result);
      setPage(0);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function change(index: number, patch: Partial<Choice>) {
    setChoices(choices.map((c, i) => i === index ? { ...c, ...patch } : c));
  }

  const links = new Set<string>();
  const issues = choices.map(c => {
    if (!c.team) return "Review possible title match";
    if (c.team !== "new") {
      if (links.has(c.team)) return "Team already linked";
      links.add(c.team);
      return "";
    }
    return "";
  });
  const firstIssue = issues.findIndex(Boolean);
  const dirty = JSON.stringify(mapping) !== JSON.stringify(preview?.columns);

  async function save() {
    if (!preview || dirty || firstIssue >= 0 || preview.errors.length) return;
    setBusy(true);
    setError("");
    try {
      const data = preview.projects.map((p, i) => {
        const c = choices[i];
        return c.team === "new" ? p : { ...p, team_id: c.team };
      });
      const result = await api<{ imported: number }>(base + "/devpost/import", data);
      modal.current?.close();
      onSaved(result.imported);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="mb-6 flex flex-wrap items-center justify-between gap-3 p-5">
    <div><h2>Devpost</h2><p>New projects stay unassigned until you assign table numbers.</p></div>
    <button onClick={() => modal.current?.showModal()}>Import Devpost CSV</button>
    <dialog ref={modal} aria-label="Import Devpost CSV" style={{width:"min(940px,94%)"}}
      onCancel={e => { if (busy) e.preventDefault(); }}
      onClose={() => {setPreview(undefined); setFile(undefined); setError(""); setChoices([]);}}>
      <fieldset disabled={busy} className="grid gap-4">
        <div className="flex flex-wrap justify-between gap-2"><h2>Import Devpost CSV</h2>
          <button onClick={() => modal.current?.close()}>Cancel</button></div>
        <label>Devpost project opt-in export (UTF-8 CSV)
          <input type="file" accept=".csv,text/csv" onChange={e => {
            const csv = e.target.files?.[0];
            if (csv) void inspect(csv, {});
            e.target.value = "";
          }}/></label>
        {file && <small>{file.name}</small>}
        {preview && <>
          <details open={dirty || !!preview.errors.length}>
            <summary className="cursor-pointer font-semibold">Column mapping</summary>
            <div className="my-3 grid gap-3 sm:grid-cols-2">
              {Object.entries(labels).map(([key,label]) => <label key={key} className="min-w-0">{label}
                <select value={mapping[key] ?? ""} onChange={e => setMapping({...mapping, [key]:e.target.value === "" ? null : Number(e.target.value)})}>
                  <option value="">{["title","url","track"].includes(key) ? "Required" : "Ignore"}</option>
                  {preview.headers.map((h,i) => <option key={i} value={i}>{h}</option>)}
                </select></label>)}
            </div>
            <button disabled={!dirty} onClick={() => file && inspect(file, mapping)}>Refresh preview</button>
          </details>
          {preview.errors.map((msg,i) => <p key={i} className="text-red-800">{msg}</p>)}
          {!dirty && !preview.errors.length && <>
            <strong>{choices.length} projects · {choices.filter(c=>c.team==="new").length} new teams · {preview.skipped} non-submitted rows skipped</strong>
            <p>Matching URLs update their linked teams. New projects will have no table yet. Existing teams keep their location. Imports update project details and main track, and add sponsor entries without removing earlier ones.</p>
            {mapping.status == null && <p className="text-amber-800">No status mapped. All rows will be included.</p>}
            {preview.projects.slice(page*pageSize,(page+1)*pageSize).map((p,j) => {
              const i = page*pageSize+j, c = choices[i];
              const linked = teams.some(t => t.devpost_url === p.url);
              return <div key={p.url} className="grid gap-3 border-t border-slate-200 pt-3">
                <div><a className="font-semibold underline" href={p.url} target="_blank" rel="noreferrer">{p.title}</a>
                  <p>Row {p.row} · {p.track} · {p.sponsors.length} sponsor entries</p>
                  <details><summary className="cursor-pointer text-sm">Project details</summary>
                    <p className="break-words">{p.sponsors.join(" · ")}</p><p className="break-words">{p.description}</p></details>
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <label className="min-w-0">Roster match<select disabled={linked} value={c.team} onChange={e => change(i,{team:e.target.value})}>
                    <option value="">Choose team</option><option value="new">Create new</option>
                    {teams.filter(t => !t.devpost_url || t.devpost_url === p.url).map(t =>
                      <option key={t.id} value={t.id}>Team #{t.team_number} · {t.project_name}</option>)}
                  </select></label>
                </div>
                {issues[i] && <p className="text-red-800">{issues[i]}</p>}
              </div>;
            })}
            <div className="flex flex-wrap items-center gap-2">
              <button disabled={!page} onClick={()=>setPage(page-1)}>Previous</button>
              Page {page+1} of {Math.ceil(choices.length/pageSize)}
              <button disabled={(page+1)*pageSize>=choices.length} onClick={()=>setPage(page+1)}>Next</button>
              {firstIssue>=0 && <button onClick={()=>setPage(Math.floor(firstIssue/pageSize))}>Review {issues.filter(Boolean).length} issues</button>}
              <button className="primary ml-auto" disabled={firstIssue>=0} onClick={save}>Confirm import</button>
            </div>
          </>}
        </>}
        {busy && <p role="status">Processing…</p>}
        {error && <p role="alert" className="text-red-800">{error}</p>}
      </fieldset>
    </dialog>
  </section>;
}
