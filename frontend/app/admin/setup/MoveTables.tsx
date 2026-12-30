import { useRef, useState } from "react";
import { api, type Room, type TableLocation, type Team } from "../../../lib/api";
import { expand, ranges } from "./RoomTables";

type Props = {
  rooms: Room[];
  tables: TableLocation[];
  teams: Team[];
  buildingName: (id: string) => string | undefined;
  base: string;
  onMoved: (notice: string) => void;
};

export default function MoveTables({ rooms, tables, teams, buildingName, base, onMoved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [source, setSource] = useState("");
  const [destination, setDestination] = useState("");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const label = (room: Room) => buildingName(room.building_id) + " · " + room.name;
  const available = tables.filter((t) => t.room_id === source).map((t) => t.table_number);
  const target = rooms.find((r) => r.id === destination);
  let selected: number[] = [];
  let issue = "";
  try {
    selected = Array.from(new Set(expand(input))).sort((a, b) => a - b);
    const invalid = selected.find((n) => !available.includes(n));
    if (invalid) issue = "Table " + invalid + " is outside the selected room.";
  } catch (e) {
    issue = (e as Error).message;
  }
  const affected = teams.filter((t) => t.table_number !== null && selected.includes(t.table_number));

  async function move() {
    if (!target || issue || !selected.length) return;
    setBusy(true);
    try {
      await api(base + "/tables/move", {
        source_room: source,
        destination_room: destination,
        tables: selected,
      });
      dialog.current?.close();
      onMoved("Moved " + ranges(selected) + " to " + label(target));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        onClick={() => {
          setSource(tables[0].room_id);
          setDestination("");
          setInput("");
          setError("");
          dialog.current?.showModal();
        }}
      >
        Move tables
      </button>
      <dialog
        ref={dialog}
        aria-label="Move tables"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <fieldset disabled={busy} className="grid gap-4">
          <h2>Move tables</h2>
          <label>
            From
            <select
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setDestination("");
                setInput("");
                setError("");
              }}
            >
              {rooms
                .filter((r) => tables.some((t) => t.room_id === r.id))
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {label(r)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Table numbers
            <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="12, 15-18" maxLength={500} />
          </label>
          <p>In this room · {ranges(available)}</p>
          <label>
            To
            <select value={destination} onChange={(e) => setDestination(e.target.value)}>
              <option value="">Choose a destination</option>
              {rooms
                .filter((r) => r.id !== source)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {label(r)}
                  </option>
                ))}
            </select>
          </label>
          {!!selected.length && !issue && target && (
            <div className="rounded-lg bg-orange-50 p-3">
              <strong>
                {ranges(selected)} → {label(target)}
              </strong>
              <p>{affected.length} assigned projects will move with their tables. Numbers stay the same.</p>
              <ul className="max-h-40 overflow-auto text-sm">
                {affected.map((t) => (
                  <li key={t.id}>
                    Table {t.table_number} · Team #{t.team_number} · {t.project_name}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {(issue || error) && (
            <p role="alert" className="text-red-800">
              {issue || error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button onClick={() => dialog.current?.close()}>Cancel</button>
            <button className="primary" disabled={!target || !!issue || !selected.length} onClick={move}>
              Confirm move
            </button>
          </div>
        </fieldset>
      </dialog>
    </>
  );
}
