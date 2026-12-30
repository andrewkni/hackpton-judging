import { useState } from "react";
import { api, type Room, type TableLocation, type Team } from "../../../lib/api";
import Link from "next/link";
import DevpostImport from "./DevpostImport";
import TrashButton from "./TrashButton";

type Props = {
  base: string;
  teams: Team[];
  tables: TableLocation[];
  availableTables: number;
  rooms: Room[];
  editable: boolean;
  live: boolean;
  buildingName: (id: string) => string | undefined;
  onRegister: () => void;
  onSaved: (message: string) => void;
};

export default function Roster({
  base,
  teams,
  tables,
  availableTables,
  rooms,
  editable,
  live,
  buildingName,
  onRegister,
  onSaved,
}: Props) {
  const [assigning, setAssigning] = useState(false);
  const [preview, setPreview] = useState<Record<string, number>>();
  const [draft, setDraft] = useState<Record<string, { text: string; previous: number | null }>>({});
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const roomsById = new Map(rooms.map((r) => [r.id, r]));
  const locations = new Map(tables.map((t) => [t.table_number, roomsById.get(t.room_id)]));
  const assigned = teams.filter((t) => t.table_number !== null).length;
  const noTablesLeft = assigned >= tables.length;
  const shortage = teams.length - tables.length;

  // Validate every row before applying the search filter.
  const counts = new Map<number, number>();
  const edits: Record<string, { previous: number | null; number: number | null }> = {};
  const rows = teams
    .map((team) => {
      const text = preview ? String(preview[team.id] ?? "") : (draft[team.id]?.text ?? String(team.table_number ?? ""));
      const number = text === "" ? null : /^\d+$/.test(text) ? Number(text) : NaN;
      if (number !== null) counts.set(number, (counts.get(number) ?? 0) + 1);
      const pending = draft[team.id];
      if (!preview && pending && (number !== team.table_number || pending.previous !== team.table_number)) {
        edits[team.id] = { previous: pending.previous, number };
      }
      const room = number === null ? undefined : locations.get(number);
      return { team, text, number, room, building: room && buildingName(room.building_id) };
    })
    .map((row) => {
      const issue =
        row.number === null
          ? live && edits[row.team.id]
            ? "Required"
            : ""
          : !Number.isInteger(row.number)
            ? "Use digits only"
            : !row.room
              ? "Not mapped"
              : counts.get(row.number)! > 1
                ? "Duplicate table"
                : "";
      return { ...row, issue };
    });
  const changes = Object.keys(edits).length;
  const invalid = rows.filter((r) => r.issue).length;
  const visible = rows.filter(({ team, room, building }) =>
    [team.project_name, preview?.[team.id] ?? team.table_number, team.team_number, room?.name, building]
      .join(" ")
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  if (preview) visible.sort((a, b) => preview[a.team.id] - preview[b.team.id]);
  const reason = assigned
    ? "Delete table assignments first"
    : changes
      ? "Save or discard your edits first"
      : shortage > 0
        ? "Map more tables first"
        : "";

  async function submit(action: "save" | "clear" | "assign") {
    if (
      action === "clear" &&
      !window.confirm("Delete all " + assigned + " table assignments? Teams and the venue map will stay intact.")
    )
      return;
    setBusy(true);
    setError("");
    try {
      const endpoint = base + "/teams/table-assignments";
      if (action === "save") {
        await api(endpoint, edits);
        setDraft({});
      }
      if (action === "clear") {
        await api(endpoint, undefined, "DELETE");
        setPreview(undefined);
        setDraft({});
        setAssigning(false);
      }
      if (action === "assign") {
        const overrides = Object.fromEntries(
          Object.entries(draft)
            .filter(([, value]) => value.text !== "")
            .map(([id, value]) => [id, Number(value.text)]),
        );
        const result = await api<Record<string, number>>(base + "/teams/assign-tables", {
          overrides,
          confirm: preview,
        });
        if (!preview) {
          setPreview(result);
          setSearch("");
          return;
        }
        setPreview(undefined);
        setDraft({});
        setAssigning(false);
      }
      onSaved(action === "clear" ? "Table assignments deleted" : "Table assignments saved");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteTeam(team: Team) {
    if (!window.confirm(`Delete “${team.project_name}” from the roster?`)) return;
    setBusy(true);
    setError("");
    try {
      await api(base + "/teams/" + team.id, undefined, "DELETE");
      onSaved(`Deleted ${team.project_name}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="team-roster">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <h2>
              {preview ? "Review table assignments" : assigning ? "Table number overrides" : "Teams"} ({teams.length})
            </h2>
            {live && !assigning && (
              <p className="text-sm text-slate-600">Live judging · Only teams outside active batches can move.</p>
            )}
            {editable && (
              <p>
                {preview
                  ? "Check the proposed placements before saving."
                  : assigning
                    ? "Enter any fixed table numbers below. Leave Auto cells blank to fill remaining tables in Devpost URL order."
                    : "Edit table numbers directly. Clear a cell to unassign its team."}
              </p>
            )}
            {!assigning && (
              <p className="text-sm text-slate-600">
                {availableTables} tables available ·{" "}
                <Link className="underline" href="/admin/setup/venues" scroll={false}>
                  Edit table map
                </Link>
              </p>
            )}
          </div>
          <div className="flex w-full flex-wrap gap-2 sm:w-auto">
            {editable && !!teams.length && (
              <button
                type="button"
                className="border-red-200! text-red-700 hover:bg-red-50"
                disabled={busy || changes > 0 || assigning || !!preview}
                onClick={async () => {
                  if (!window.confirm(`Delete all ${teams.length} teams? This cannot be undone.`)) return;
                  setBusy(true);
                  setError("");
                  try {
                    const result = await api<{ deleted: number }>(base + "/teams/delete-all", undefined, "DELETE");
                    onSaved(`Deleted ${result.deleted} teams`);
                  } catch (e) {
                    setError((e as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Delete all teams
              </button>
            )}
            {!!teams.length && (
              <input
                className="w-full sm:w-auto"
                type="search"
                aria-label="Search teams"
                placeholder="Search roster"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            )}
            {(editable || live) && !assigning && (
              <span title={noTablesLeft ? "No tables left, please add more tables" : undefined}>
                <button disabled={busy || !!changes || noTablesLeft} onClick={onRegister}>
                  + Register team
                </button>
              </span>
            )}
          </div>
        </div>
        {(assigning || !!changes) && (
          <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-orange-50 px-5 py-3">
            {invalid ? (
              <div role="alert" className="text-red-800">
                Check {invalid} rows for missing, duplicate or unmapped tables.
                {search && <button onClick={() => setSearch("")}>Show all</button>}
              </div>
            ) : (
              <strong>
                {assigning
                  ? Object.values(draft).filter((value) => value.text).length + " overrides"
                  : changes + " unsaved changes"}
              </strong>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                disabled={busy}
                onClick={() => {
                  setDraft({});
                  setError("");
                  setAssigning(false);
                  setPreview(undefined);
                }}
              >
                {assigning ? "Cancel" : "Discard"}
              </button>
              {preview && (
                <button
                  disabled={busy}
                  onClick={() => {
                    setPreview(undefined);
                    setSearch("");
                    setError("");
                  }}
                >
                  Edit overrides
                </button>
              )}
              <button
                className="primary"
                disabled={busy || !!invalid}
                onClick={() => submit(assigning ? "assign" : "save")}
              >
                {preview ? "Save assignments" : assigning ? "Preview assignments" : "Save changes"}
              </button>
            </div>
          </div>
        )}
        {error && (
          <p role="alert" className="p-4 text-red-800">
            {error}
          </p>
        )}
        {visible.length ? (
          <div className="max-h-[65vh] overflow-y-auto overflow-x-hidden">
            <table className="roster-table w-full">
              <colgroup>
                <col className="w-36" />
                <col />
                <col className="w-[17%]" />
                <col className="w-[13%]" />
                {editable && <col className="w-16" />}
              </colgroup>
              <thead className="sticky top-0 z-1">
                <tr>
                  {["Table", "Project", "Building", "Room", ...(editable ? ["\u200b"] : [])].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map(({ team: t, text, room, building, issue }) => (
                  <tr key={t.id} className={issue ? "bg-red-50" : edits[t.id] ? "bg-orange-50" : ""}>
                    <td>
                      <span className="roster-label">Table</span>
                      {(editable || live) && !preview ? (
                        <input
                          className="table-cell-input"
                          inputMode="numeric"
                          placeholder={assigning ? "Auto" : "—"}
                          aria-label={(assigning ? "Override for " : "Table for ") + t.project_name}
                          aria-invalid={!!issue}
                          disabled={busy}
                          value={text}
                          onFocus={(e) => e.target.select()}
                          onChange={(e) => {
                            const text = e.target.value.trim();
                            const next = { ...draft };
                            if (text === String(t.table_number ?? "")) delete next[t.id];
                            else next[t.id] = { text, previous: draft[t.id] ? draft[t.id].previous : t.table_number };
                            setDraft(next);
                            setError("");
                          }}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              const row = e.currentTarget.closest("tr");
                              (e.shiftKey ? row?.previousElementSibling : row?.nextElementSibling)
                                ?.querySelector("input")
                                ?.focus();
                            }
                          }}
                        />
                      ) : (
                        text || "Unassigned"
                      )}
                      {preview && draft[t.id]?.text && <small className="ml-2 text-orange-800">Override</small>}
                      {issue && <p className="text-red-800">{issue}</p>}
                    </td>
                    <td className="table-project font-semibold">
                      {t.devpost_url ? (
                        <a className="underline" href={t.devpost_url} target="_blank" rel="noreferrer">
                          {t.project_name}
                        </a>
                      ) : (
                        t.project_name
                      )}
                      {t.main_track && <p>{t.main_track}</p>}
                      {!!t.sponsors.length && (
                        <details className="font-normal">
                          <summary>
                            {t.sponsors.length} sponsor {t.sponsors.length === 1 ? "entry" : "entries"}
                          </summary>
                          {t.sponsors.map((s) => (
                            <p key={s}>{s}</p>
                          ))}
                        </details>
                      )}
                    </td>
                    <td>
                      <span className="roster-label">Building</span>
                      {building ?? "—"}
                    </td>
                    <td>
                      <span className="roster-label">Room</span>
                      {room?.name ?? "—"}
                    </td>
                    {editable && (
                      <td className="roster-actions text-right">
                        <TrashButton
                          label={`Delete ${t.project_name}`}
                          title="Delete team"
                          disabled={busy || assigning || !!preview || changes > 0}
                          onClick={() => void deleteTeam(t)}
                        />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="px-5 pb-6">{search ? "No matching teams." : "No teams registered yet."}</p>
        )}
      </section>
      {editable && !assigning && !!teams.length && (
        <section style={{ overflow: "visible" }} className="mt-4 flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <h2>Table assignments</h2>
            <p>
              {assigned} assigned · {teams.length - assigned} unassigned
            </p>
            {shortage > 0 && <p className="text-amber-800">Map {shortage} more tables to place all projects.</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              className="text-red-700"
              disabled={busy || !assigned || changes > 0}
              onClick={() => submit("clear")}
            >
              Delete table assignments
            </button>
            <span className="group relative" tabIndex={reason ? 0 : undefined} aria-label={reason || undefined}>
              <button
                className="primary auto-assign"
                disabled={busy || !!reason}
                onClick={() => {
                  setPreview(undefined);
                  setDraft({});
                  setAssigning(true);
                  setSearch("");
                  setError("");
                }}
              >
                Assign table numbers
              </button>
              {reason && (
                <span
                  role="tooltip"
                  className="pointer-events-none absolute right-0 bottom-full z-10 mb-1 hidden rounded-md bg-slate-900 px-3 py-2 text-xs text-white group-hover:block group-focus:block"
                >
                  {reason}
                </span>
              )}
            </span>
          </div>
        </section>
      )}
      {editable && !assigning && (
        <fieldset disabled={busy || changes > 0} className="mt-4">
          <DevpostImport
            base={base}
            teamCount={teams.length}
            onSaved={(count) => onSaved("Imported " + count + " Devpost projects")}
          />
        </fieldset>
      )}
    </>
  );
}
