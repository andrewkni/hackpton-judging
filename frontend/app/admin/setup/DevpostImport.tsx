import { useRef, useState } from "react";
import { api } from "../../../lib/api";

type Project = {
  row: number;
  title: string;
  url: string;
  track: string;
  sponsors: string[];
  description: string;
};
type Mapping = Record<string, number | null>;
type Preview = {
  headers: string[];
  columns: Mapping;
  projects: Project[];
  errors: string[];
  skipped: number;
};
type Props = {
  base: string;
  teamCount: number;

  onSaved: (count: number) => void;
};
const labels = {
  title: "Project title",
  url: "Submission URL",
  track: "Main track",
  sponsor: "Sponsor track",
  description: "Description",
  status: "Project status",
};
const pageSize = 10;

export default function DevpostImport({ base, teamCount, onSaved }: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [mapping, setMapping] = useState<Mapping>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);

  async function inspect(csv: File, columns: Mapping) {
    setFile(csv);
    setBusy(true);
    setError("");
    setPreview(undefined);
    try {
      if (csv.size > 30 * 1024 * 1024) throw new Error("Choose a CSV under 30 MB.");
      const body = new FormData();
      body.append("file", csv);
      body.append("mapping", JSON.stringify(columns));
      const result = await api<Preview>(base + "/devpost/preview", body);
      setMapping(result.columns);
      setPreview(result);
      setPage(0);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const dirty = JSON.stringify(mapping) !== JSON.stringify(preview?.columns);

  async function save() {
    if (!preview || dirty || preview.errors.length) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<{ imported: number }>(base + "/devpost/import", {
        projects: preview.projects,
      });
      modal.current?.close();
      onSaved(result.imported);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mb-6 flex flex-wrap items-center justify-between gap-3 p-5">
      <div>
        <h2>Devpost</h2>
        <p>New projects stay unassigned until you assign table numbers.</p>
        <p className="mt-1 font-bold text-red-700">Resets all current team entries and table assignments.</p>
      </div>
      <button onClick={() => modal.current?.showModal()}>Import Devpost CSV</button>
      <dialog
        ref={modal}
        aria-label="Import Devpost CSV"
        className="max-h-[90vh] overflow-y-auto"
        style={{ width: "min(940px,94%)" }}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
        onClose={() => {
          setPreview(undefined);
          setFile(undefined);
          setError("");
        }}
      >
        <fieldset disabled={busy} className="grid gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
            <div>
              <h2>Import Devpost CSV</h2>
              <p className="mt-1 text-sm text-slate-600">Upload, review, then replace the project roster.</p>
            </div>
            <button type="button" onClick={() => modal.current?.close()}>
              Close
            </button>
          </div>
          <label>
            Devpost project opt-in export (UTF-8 CSV)
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => {
                const csv = e.target.files?.[0];
                if (csv) void inspect(csv, {});
                e.target.value = "";
              }}
            />
          </label>
          {file && <small>{file.name}</small>}
          {preview && (
            <>
              <details open={dirty || !!preview.errors.length} className="rounded-xl border border-slate-200 p-4">
                <summary className="cursor-pointer font-semibold">
                  Column mapping <span className="font-normal text-slate-500">· adjust if needed</span>
                </summary>
                <div className="my-3 grid gap-3 sm:grid-cols-2">
                  {Object.entries(labels).map(([key, label]) => (
                    <label key={key} className="min-w-0">
                      {label}
                      <select
                        value={mapping[key] ?? ""}
                        onChange={(e) =>
                          setMapping({ ...mapping, [key]: e.target.value === "" ? null : Number(e.target.value) })
                        }
                      >
                        <option value="">{["title", "url", "track"].includes(key) ? "Required" : "Ignore"}</option>
                        {preview.headers.map((h, i) => (
                          <option key={i} value={i}>
                            {h}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                <button disabled={!dirty} onClick={() => file && inspect(file, mapping)}>
                  Refresh preview
                </button>
              </details>
              {preview.errors.map((msg, i) => (
                <p key={i} role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
                  {msg}
                </p>
              ))}
              {!dirty && !preview.errors.length && (
                <>
                  {teamCount > 0 && (
                    <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-4">
                      <div className="flex items-start gap-3">
                        <span aria-hidden="true" className="mt-0.5 text-xl">
                          ⚠
                        </span>
                        <div className="min-w-0 flex-1">
                          <strong className="text-amber-950">This import will replace the current roster</strong>
                          <p className="mt-1 text-sm text-amber-900">
                            It will remove {teamCount} existing {teamCount === 1 ? "team" : "teams"} and their sponsor
                            entries. Venue setup and event settings will stay intact.
                          </p>
                        </div>
                      </div>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-4 py-3">
                    <strong>{preview.projects.length} projects</strong>
                    <span className="text-sm text-slate-600">{preview.skipped} non-submitted rows skipped</span>
                  </div>
                  <p className="text-sm text-slate-600">Imported projects start without table assignments.</p>
                  {mapping.status == null && (
                    <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                      No status column is mapped, so all rows will be included.
                    </p>
                  )}
                  {preview.projects.slice(page * pageSize, (page + 1) * pageSize).map((p) => {
                    return (
                      <article key={p.url} className="rounded-xl border border-slate-200 p-4">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0">
                            <a
                              className="font-semibold text-slate-950 underline decoration-slate-300 underline-offset-2"
                              href={p.url}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {p.title}
                            </a>
                            <p className="mt-1 text-sm text-slate-600">
                              Row {p.row} <span aria-hidden="true">·</span> {p.track}
                            </p>
                          </div>
                          {!!p.sponsors.length && (
                            <span className="rounded-full bg-orange-50 px-3 py-1 text-xs font-semibold text-orange-900">
                              {p.sponsors.length} sponsor {p.sponsors.length === 1 ? "entry" : "entries"}
                            </span>
                          )}
                        </div>
                        <details className="mt-3 border-t border-slate-100 pt-3">
                          <summary className="cursor-pointer text-sm font-medium text-slate-700">
                            Project details
                          </summary>
                          {!!p.sponsors.length && <p className="mt-2 break-words text-sm">{p.sponsors.join(" · ")}</p>}
                          <p className="mt-2 break-words text-sm text-slate-600">
                            {p.description || "No description provided."}
                          </p>
                        </details>
                      </article>
                    );
                  })}
                  <div className="sticky bottom-0 flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur">
                    <button disabled={!page} onClick={() => setPage(page - 1)}>
                      Previous
                    </button>
                    Page {page + 1} of {Math.ceil(preview.projects.length / pageSize)}
                    <button
                      disabled={(page + 1) * pageSize >= preview.projects.length}
                      onClick={() => setPage(page + 1)}
                    >
                      Next
                    </button>
                    <button className="primary ml-auto" onClick={save}>
                      {teamCount > 0 ? "Replace roster and import" : "Import projects"}
                    </button>
                  </div>
                </>
              )}
            </>
          )}
          {busy && <p role="status">Processing…</p>}
          {error && (
            <p role="alert" className="text-red-800">
              {error}
            </p>
          )}
        </fieldset>
      </dialog>
    </section>
  );
}
