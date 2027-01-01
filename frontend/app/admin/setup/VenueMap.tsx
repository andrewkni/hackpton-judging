import { useMemo } from "react";
import type { Named, Room, Team, TableLocation } from "../../../lib/api";
import MoveTables from "./MoveTables";
import RoomTables from "./RoomTables";

type Props = {
  base: string;
  buildings: Named[];
  rooms: Room[];
  teams: Team[];
  tables: TableLocation[];
  availableCount: number;
  live: boolean;
  editable: boolean;
  buildingName: (id: string | null) => string | undefined;
  open: (action: "building" | "room", buildingId?: string) => void;
  onChanged: (message: string) => void;
  onTablesSaved: (room: Room, numbers: number[]) => void;
};

export default function VenueMap({
  base,
  buildings,
  rooms,
  teams,
  tables,
  availableCount,
  live,
  editable,
  buildingName,
  open,
  onChanged,
  onTablesSaved,
}: Props) {
  const roomsByBuilding = useMemo(() => {
    const grouped = new Map<string, Room[]>();
    for (const room of rooms) {
      const group = grouped.get(room.building_id) ?? [];
      group.push(room);
      grouped.set(room.building_id, group);
    }
    return grouped;
  }, [rooms]);
  const tablesByRoom = useMemo(() => {
    const grouped = new Map<string, number[]>();
    for (const table of tables) {
      const group = grouped.get(table.room_id) ?? [];
      group.push(table.table_number);
      grouped.set(table.room_id, group);
    }
    return grouped;
  }, [tables]);

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2>Table map</h2>
          <p>Table numbers are unique across the event. Moving a table keeps its team ID and assignment.</p>
          {live && (
            <p className="text-sm text-slate-600">Live judging · Only tables outside active batches can move.</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div
            className="flex items-center gap-2"
            aria-label={tables.length + " tables mapped, " + availableCount + " available"}
          >
            <span className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
              <strong className="text-slate-900">{tables.length}</strong> mapped
            </span>
            <span className="rounded-lg border border-orange-200 bg-orange-50 px-3 py-2 text-sm text-slate-700">
              <strong className="text-slate-900">{availableCount}</strong> available
            </span>
          </div>
          {(editable || live) && (
            <div className="flex flex-wrap gap-2">
              {rooms.length > 1 && tables.length > 0 && (
                <MoveTables
                  rooms={rooms}
                  teams={teams}
                  tables={tables}
                  buildingName={buildingName}
                  base={base}
                  onMoved={onChanged}
                />
              )}
              {editable && <button onClick={() => open("building")}>+ Add building</button>}
            </div>
          )}
        </div>
      </div>
      {!buildings.length && (
        <section className="mb-5 p-6">Add your first building, then create a room to map its tables.</section>
      )}
      {buildings.map((building) => {
        const locations = roomsByBuilding.get(building.id) ?? [];
        const count = locations.reduce((total, room) => total + (tablesByRoom.get(room.id)?.length ?? 0), 0);
        return (
          <section key={building.id} className="mb-5">
            <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-5 py-4">
              <div>
                <h2>{building.name}</h2>
                <p>
                  {locations.length} room{locations.length === 1 ? "" : "s"} · {count} table
                  {count === 1 ? "" : "s"}
                </p>
              </div>
              {editable && <button onClick={() => open("room", building.id)}>+ Add room</button>}
            </div>
            {!locations.length && <p className="p-5">Add a room to assign tables in this building.</p>}
            {locations.map((room) => (
              <RoomTables
                key={room.id}
                room={room}
                base={base}
                editable={editable}
                onDeleted={() => onChanged("Deleted room " + room.name)}
                numbers={tablesByRoom.get(room.id) ?? []}
                refresh={(numbers) => onTablesSaved(room, numbers)}
              />
            ))}
          </section>
        );
      })}
    </>
  );
}
