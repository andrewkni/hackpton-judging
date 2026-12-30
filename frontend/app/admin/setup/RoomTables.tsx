import { useState, type FormEvent } from "react";
import { api, type Room } from "../../../lib/api";

export function ranges(numbers: number[]) {
  const groups: string[] = [];
  for (let i = 0; i < numbers.length; i++) {
    const start = numbers[i];
    while (numbers[i + 1] === numbers[i] + 1) i++;
    groups.push(start === numbers[i] ? String(start) : start + "-" + numbers[i]);
  }
  return groups.join(", ");
}

export function expand(value: string) {
  if (!value.trim()) return [];
  return value.split(",").flatMap((part) => {
    const match = part.trim().match(/^(\d+)(?:\s*[-–]\s*(\d+))?$/);
    if (!match) throw new Error("Use numbers or ranges separated by commas.");
    const from = Number(match[1]),
      to = Number(match[2] ?? match[1]);
    if (from < 1 || to < from || to > 2147483647 || to - from >= 10000)
      throw new Error("Enter a positive range of up to 10,000 tables in ascending order.");
    return Array.from({ length: to - from + 1 }, (_, i) => from + i);
  });
}

export default function RoomTables({
  room,
  numbers,
  base,
  editable,
  refresh,
  onDeleted,
}: {
  onDeleted: () => void;
  room: Room;
  numbers: number[];
  base: string;
  editable: boolean;
  refresh: (numbers: number[]) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function remove() {
    const detail = numbers.length ? " This also removes its " + numbers.length + " mapped tables." : "";
    if (!window.confirm("Delete room " + room.name + "?" + detail + " Assigned projects cannot be deleted here."))
      return;
    setBusy(true);
    try {
      await api(base + "/rooms/" + room.id, undefined, "DELETE");
      onDeleted();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const next = expand(String(new FormData(e.currentTarget).get("ranges")));
      if (!next.length && !window.confirm("Clear all tables in this room?")) return;
      await api(base + "/rooms/" + room.id + "/tables", next);
      setEditing(false);
      refresh(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="border-t border-slate-100 px-5 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex min-w-36 items-center gap-2 font-semibold">
          {room.name}
          {editable && (
            <button
              className="trash"
              type="button"
              disabled={busy}
              onClick={remove}
              title="Delete room"
              aria-label={"Delete room " + room.name}
            >
              <svg
                width="17"
                height="17"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7M14 10v7" />
              </svg>
            </button>
          )}
        </div>
        {editable && (editing || !numbers.length) ? (
          <form className="flex flex-1 flex-wrap gap-2" onSubmit={save}>
            <input
              className="min-w-40 flex-1"
              name="ranges"
              aria-label={"Tables for " + room.name}
              onChange={() => setEditing(true)}
              defaultValue={ranges(numbers)}
              placeholder="1-20, 25, 30-35"
              maxLength={500}
            />
            <button className="primary" disabled={busy}>
              Save tables
            </button>
            {!!numbers.length && (
              <button
                type="button"
                onClick={() => {
                  setEditing(false);
                  setError("");
                }}
              >
                Cancel
              </button>
            )}
          </form>
        ) : (
          <>
            <span className="flex-1">{numbers.length ? "Tables " + ranges(numbers) : "No tables"}</span>
            <small>{numbers.length} total</small>
            {editable && <button onClick={() => setEditing(true)}>Edit tables</button>}
          </>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-red-800">
          {error}
        </p>
      )}
    </div>
  );
}
