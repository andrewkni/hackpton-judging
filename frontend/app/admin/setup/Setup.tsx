"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { pollWhileVisible } from "../../../lib/polling";
import Link from "next/link";
import HackathonSettings from "./HackathonSettings";
import ExportSpreadsheet from "./ExportSpreadsheet";
import Judges from "./Judges";
import PracticeRound from "./PracticeRound";
import LiveDashboard from "./LiveDashboard";
import FinalistSelection from "./FinalistSelection";
import Roster from "./Roster";
import MoveTables from "./MoveTables";
import RoomTables from "./RoomTables";
import { api, type JudgingEvent, type Named, type Room, type Team, type TableLocation } from "../../../lib/api";

const actions = { event: "Create event", building: "Add building", room: "Add room", team: "Register team" };
type Action = keyof typeof actions;

const steps = [
  { path: "", title: "Hackathon settings" },
  { path: "/venues", title: "Venues & tables" },
  { path: "/judges", title: "Judges & check-in" },
  { path: "/teams", title: "Teams & Devpost" },
  { path: "/practice", title: "Practice round" },
  { path: "/live", title: "Live judging" },
  { path: "/finalists", title: "Finalist selection" },
];

function fetchSetup(prefix: string) {
  return Promise.all([
    api<Named[]>(prefix + "/buildings"),
    api<Room[]>(prefix + "/rooms"),
    api<Team[]>(prefix + "/teams"),
    api<TableLocation[]>(prefix + "/tables"),
  ]);
}

export default function Setup({ pathname }: { pathname: string }) {
  const setupPath = "/admin/setup";
  const step = steps.find((item) => setupPath + item.path === pathname) ?? steps[0];
  const [tables, setTables] = useState<TableLocation[]>([]);
  const [events, setEvents] = useState<JudgingEvent[]>([]);
  const [selected, setSelected] = useState("");
  const [pendingEvent, setPendingEvent] = useState("");
  const [buildings, setBuildings] = useState<Named[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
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

  const [action, setAction] = useState<Action>("event");
  const [building, setBuilding] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const loadVersion = useRef(0);
  const current = events.find((e) => e.id === selected);
  const editable = current?.status === "setup";
  const live = current?.status === "live";
  const tracks = Array.from(
    new Set([...(current?.main_tracks ?? []), ...teams.map((t) => t.main_track?.trim() || "")].filter(Boolean)),
  ).sort();
  const sponsorTracks = Array.from(
    new Set([...(current?.sponsor_tracks ?? []), ...teams.flatMap((t) => t.sponsors)].filter(Boolean)),
  ).sort();
  const base = "/" + selected;

  async function load(id?: string, refreshEvents = false) {
    const version = ++loadVersion.current;
    setLoading(true);
    setError("");

    try {
      const list = refreshEvents || !events.length ? await api<JudgingEvent[]>("") : events;
      if (version !== loadVersion.current) return;
      const preferred = id || localStorage.getItem("event");
      const event = list.find((e) => e.id === preferred) ?? list[0];
      if (!event) {
        if (version === loadVersion.current) {
          setEvents(list);
          setSelected("");
          setBuildings([]);
          setRooms([]);
          setTeams([]);
          setTables([]);
        }
        return;
      }
      const prefix = "/" + event.id;
      const [venues, locations, roster, map] = await fetchSetup(prefix);
      if (version !== loadVersion.current) return;
      if (refreshEvents || !events.length) setEvents(list);
      setSelected(event.id);
      setPendingEvent("");
      localStorage.setItem("event", event.id);
      setBuildings(venues);
      setRooms(locations);
      setTeams(roster);
      setTables(map);
    } catch (err) {
      if (version === loadVersion.current) {
        setError((err as Error).message);
        setPendingEvent("");
      }
    } finally {
      if (version === loadVersion.current) setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const [syncError, setSyncError] = useState(false);
  const revision = useRef(0);
  const saveSettings = useCallback((updated: JudgingEvent) => {
    revision.current++;
    setEvents((previous) => previous.map((event) => (event.id === updated.id ? updated : event)));
  }, []);

  useEffect(() => {
    if (!selected || loading || error) return;
    let active = true;
    const stop = pollWhileVisible(
      async () => {
        const version = loadVersion.current;
        const start = revision.current;
        try {
          const [list, [venues, locations, roster, map]] = await Promise.all([
            api<JudgingEvent[]>(""),
            fetchSetup(base),
          ]);
          if (!active || version !== loadVersion.current || start !== revision.current) return;
          if (!list.some((event) => event.id === selected)) {
            setSyncError(true);
            return;
          }
          setEvents(list);
          setBuildings(venues);
          setRooms(locations);
          setTeams(roster);
          setTables(map);
          setSyncError(false);
        } catch {
          if (active) setSyncError(true);
        }
      },
      5000,
      { immediate: false },
    );
    return () => {
      active = false;
      stop();
    };
  }, [selected, base, loading, error]);

  useEffect(() => {
    setNotice("");
  }, [pathname, selected]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 3500);
    return () => window.clearTimeout(timer);
  }, [notice]);

  function open(kind: Action, buildingId = "") {
    setAction(kind);
    setBuilding(buildingId);
    setFormError("");
    setNotice("");
    dialog.current?.querySelector("form")?.reset();
    dialog.current?.showModal();
    requestAnimationFrame(() => dialog.current?.querySelector("input")?.focus());
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    setSaving(true);
    setFormError("");
    try {
      let id = selected;
      if (action === "event") {
        id = (await api<JudgingEvent>("", fields)).id;
      } else if (action === "building") {
        await api(base + "/buildings", fields);
      } else if (action === "room") {
        await api(base + "/buildings/" + building + "/rooms", fields);
      } else {
        const tableNumber = Number(fields.table_number);
        const table = available.find((t) => t.table_number === tableNumber);
        if (!table) throw new Error("Select an available table.");
        const teamData = {
          ...fields,
          main_track: fields.main_track || null,
          devpost_url: fields.devpost_url || null,
          room_id: table.room_id,
          table_number: tableNumber,
          description: fields.description || null,
          sponsors: new FormData(e.currentTarget).getAll("sponsors"),
        };
        await api(base + "/teams", teamData);
      }
      dialog.current?.close();
      setNotice(
        { event: "Event created", building: "Building added", room: "Room added", team: "Team registered" }[action],
      );
      await load(id, action === "event");
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const buildingName = (id: string | null) => buildings.find((b) => b.id === id)?.name;
  const roomName = (id: string | null) => rooms.find((r) => r.id === id)?.name;
  const occupied = new Set(teams.map((t) => t.table_number));
  const available = tables.filter((t) => !occupied.has(t.table_number));
  return (
    <>
      <main className={`setup-workspace wrap relative z-10 py-7 ${step.path === "/judges" ? "judge-workspace" : ""}`}>
        <div className="setup-heading mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
          <div className="min-w-0 wrap-anywhere">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Organizer workspace</p>
            <h1>
              {current?.name ??
                (loading ? (
                  <span
                    aria-hidden="true"
                    className="inline-block h-10 w-52 animate-pulse rounded bg-slate-200 align-middle"
                  />
                ) : (
                  "Event setup"
                ))}
            </h1>
            {current && (
              <p
                className={`mt-1 text-sm ${current.status === "live" ? "event-status-live font-bold uppercase tracking-wide" : current.status === "closed" ? "event-status-closed font-semibold" : "text-slate-600"}`}
              >
                {current.status === "live" ? "LIVE" : current.status === "closed" ? "Concluded" : "In Progress"}
              </p>
            )}
          </div>
          {!!events.length && (
            <div className="flex max-w-full flex-wrap gap-2">
              <select
                className="sm:max-w-64! transition-colors"
                aria-label="Current event"
                value={pendingEvent || selected}
                onChange={(e) => {
                  const id = e.target.value;
                  if (id === selected) return;
                  setPendingEvent(id);
                  setNotice("");
                  void load(id);
                }}
              >
                {events.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
              </select>
              {current && <ExportSpreadsheet key={current.id} eventId={current.id} disabled={!selected} />}
              <button onClick={() => open("event")}>+ New event</button>
              {loading && current && (
                <span role="status" className="self-center text-sm text-slate-500">
                  Loading event…
                </span>
              )}
            </div>
          )}
        </div>
        <div className="setup-columns grid gap-6 lg:grid-cols-[230px_minmax(0,1fr)] lg:gap-8">
          <aside className="h-fit rounded-xl border border-slate-200 bg-white p-3 shadow-sm lg:sticky lg:top-24">
            <p className="px-3 pb-2 pt-1 text-xs font-bold uppercase tracking-wider text-slate-500">Setup steps</p>
            <nav aria-label="Event setup steps" className="grid gap-1 sm:grid-cols-2 lg:grid-cols-1">
              {steps.map((item, index) => (
                <Fragment key={item.path}>
                  {index === 3 && (
                    <div
                      key="submission-boundary"
                      className="my-1 flex items-center gap-2 px-3 sm:col-span-2 lg:col-span-1"
                      aria-label="Project submission boundary"
                    >
                      <span className="h-px flex-1 bg-slate-200" />
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Submissions
                      </span>
                      <span className="h-px flex-1 bg-slate-200" />
                    </div>
                  )}
                  <Link
                    key={item.path}
                    href={setupPath + item.path}
                    scroll={false}
                    aria-current={step === item ? "step" : undefined}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-semibold ${step === item ? "bg-orange-50 text-slate-950" : "text-slate-600 hover:bg-slate-50"}`}
                  >
                    <span
                      className={`grid h-7 w-7 shrink-0 place-items-center rounded-full ${step === item ? "bg-orange-500 text-white" : "bg-slate-100 text-slate-600"}`}
                    >
                      {index + 1}
                    </span>
                    {item.path === "/live" && current?.status === "closed" ? "Judging closed" : item.title}
                  </Link>
                </Fragment>
              ))}
            </nav>
            {!loading && !!events.length && (
              <div className="mx-3 mt-3 border-t border-slate-100 pt-3 text-xs text-slate-500">
                {tables.length} {tables.length === 1 ? "table" : "tables"} mapped <span aria-hidden="true">·</span>{" "}
                {teams.length} {teams.length === 1 ? "team" : "teams"}
              </div>
            )}
            {loading && (
              <div aria-hidden="true" className="mx-3 mt-3 grid gap-2 border-t border-slate-100 pt-3">
                <div className="h-3 w-28 animate-pulse rounded bg-slate-100" />
                <div className="h-3 w-20 animate-pulse rounded bg-slate-100" />
              </div>
            )}
          </aside>
          <div
            key={step.path}
            aria-busy={loading}
            className={`setup-content min-w-0 transition-opacity duration-150 ${loading && current ? "pointer-events-none opacity-60" : "opacity-100"}`}
          >
            {syncError && <p role="alert">Couldn’t refresh event data. Retrying…</p>}
            {loading && !current ? (
              <div aria-label="Loading event setup" aria-busy="true" className="grid gap-4">
                <div className="h-24 animate-pulse rounded-xl border border-slate-200 bg-white" />
                <div className="h-40 animate-pulse rounded-xl border border-slate-200 bg-white" />
                <div className="h-40 animate-pulse rounded-xl border border-slate-200 bg-white" />
              </div>
            ) : error ? (
              <section className="grid justify-items-start gap-3 p-6">
                <p role="alert">{error}</p>
                <button onClick={() => load()}>Retry</button>
              </section>
            ) : !current ? (
              <section className="grid justify-items-center gap-4 px-5 py-16 text-center">
                <h2>Create your first event</h2>
                <p>Give your hackathon a name, then add buildings, rooms and teams.</p>
                <button className="primary" onClick={() => open("event")}>
                  Create event
                </button>
              </section>
            ) : (
              <>
                {current.status === "closed" && step.path !== "/live" && (
                  <p className="mb-4">Judging is closed. Setup is read-only.</p>
                )}
                {step.path === "/live" ? (
                  <LiveDashboard
                    key={selected}
                    base={base}
                    eventStatus={current.status}
                    eventName={current.name}
                    onStatusChange={(status) => {
                      revision.current++;
                      setEvents((previous) =>
                        previous.map((event) => (event.id === selected ? { ...event, status } : event)),
                      );
                    }}
                  />
                ) : step.path === "/finalists" ? (
                  <FinalistSelection key={selected} base={base} />
                ) : step.path === "/practice" ? (
                  <PracticeRound key={selected} base={base} buildings={buildings} />
                ) : step.path === "/judges" ? (
                  <Judges
                    key={selected}
                    base={base}
                    eventId={current.join_code}
                    buildings={buildings}
                    hasMappedTables={tables.length > 0}
                    editable={editable}
                    live={live}
                  />
                ) : step.path === "" ? (
                  <HackathonSettings
                    key={selected}
                    event={current}
                    importedMainTracks={Array.from(
                      new Set(teams.map((team) => team.main_track?.trim()).filter((track): track is string => !!track)),
                    ).sort()}
                    importedSponsorTracks={Array.from(
                      new Set(teams.flatMap((team) => team.sponsors.map((track) => track.trim())).filter(Boolean)),
                    ).sort()}
                    onSaved={saveSettings}
                  />
                ) : step.path === "/venues" ? (
                  <>
                    <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h2>Table map</h2>
                        <p>
                          Table numbers are unique across the event. Moving a table keeps its team ID and assignment.
                        </p>
                        {live && (
                          <p className="text-sm text-slate-600">
                            Live judging · Only tables outside active batches can move.
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <div
                          className="flex items-center gap-2"
                          aria-label={tables.length + " tables mapped, " + available.length + " available"}
                        >
                          <span className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
                            <strong className="text-slate-900">{tables.length}</strong> mapped
                          </span>
                          <span className="rounded-lg border border-orange-200 bg-orange-50 px-3 py-2 text-sm text-slate-700">
                            <strong className="text-slate-900">{available.length}</strong> available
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
                                onMoved={(message) => {
                                  setNotice(message);
                                  void load(selected);
                                }}
                              />
                            )}
                            {editable && <button onClick={() => open("building")}>+ Add building</button>}
                          </div>
                        )}
                      </div>
                    </div>
                    {!buildings.length && (
                      <section className="mb-5 p-6">
                        Add your first building, then create a room to map its tables.
                      </section>
                    )}
                    {buildings.map((b) => {
                      const locations = roomsByBuilding.get(b.id) ?? [];
                      const count = locations.reduce(
                        (total, room) => total + (tablesByRoom.get(room.id)?.length ?? 0),
                        0,
                      );
                      return (
                        <section key={b.id} className="mb-5">
                          <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-5 py-4">
                            <div>
                              <h2>{b.name}</h2>
                              <p>
                                {locations.length} room{locations.length === 1 ? "" : "s"} · {count} table
                                {count === 1 ? "" : "s"}
                              </p>
                            </div>
                            {editable && <button onClick={() => open("room", b.id)}>+ Add room</button>}
                          </div>
                          {!locations.length && <p className="p-5">Add a room to assign tables in this building.</p>}
                          {locations.map((room) => (
                            <RoomTables
                              key={room.id}
                              room={room}
                              base={base}
                              editable={editable}
                              onDeleted={() => {
                                setNotice("Deleted room " + room.name);
                                void load(selected);
                              }}
                              numbers={tablesByRoom.get(room.id) ?? []}
                              refresh={(numbers) => {
                                revision.current++;
                                setTables((previous) =>
                                  [
                                    ...previous.filter((t) => t.room_id !== room.id),
                                    ...numbers.map((table_number) => ({ room_id: room.id, table_number })),
                                  ].sort((a, b) => a.table_number - b.table_number),
                                );
                                setNotice("Tables saved for " + room.name);
                              }}
                            />
                          ))}
                        </section>
                      );
                    })}
                  </>
                ) : (
                  <>
                    <Roster
                      key={selected}
                      base={base}
                      teams={teams}
                      tables={tables}
                      availableTables={available.length}
                      editable={editable}
                      live={live}
                      rooms={rooms}
                      buildingName={buildingName}
                      onRegister={() => open("team")}
                      onSaved={(message) => {
                        setNotice(message);
                        void load(selected);
                      }}
                    />
                  </>
                )}
              </>
            )}
          </div>
        </div>
      </main>
      {notice && (
        <div
          role="status"
          className="fixed bottom-5 right-5 z-30 max-w-[min(26rem,calc(100vw-2rem))] rounded-xl border border-green-200 bg-white px-4 py-3 text-sm font-semibold text-green-900 shadow-lg"
        >
          {notice}
        </div>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="form-title"
        onCancel={(e) => {
          if (saving) e.preventDefault();
        }}
      >
        <form key={action + building} className="grid gap-4" onSubmit={save}>
          <h2 id="form-title">{actions[action]}</h2>
          {action === "room" && <p>{buildingName(building)}</p>}
          {action !== "team" ? (
            <label>
              {action === "event" ? "Event" : action === "building" ? "Building" : "Room"} name
              <input name="name" required maxLength={100} />
            </label>
          ) : (
            <>
              <label>
                Project name
                <input name="project_name" required maxLength={100} />
              </label>
              <label>
                Main track
                <select name="main_track" required={live} defaultValue="">
                  <option value="">No main track</option>
                  {tracks.map((track) => (
                    <option key={track} value={track}>
                      {track}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Devpost link (optional)
                <input name="devpost_url" type="url" placeholder="https://devpost.com/software/…" />
              </label>
              {!!sponsorTracks.length && (
                <fieldset className="grid gap-2">
                  <legend className="mb-2 text-sm font-semibold">Sponsor tracks (optional)</legend>
                  {sponsorTracks.map((track) => (
                    <label key={track} className="sponsor-track-option font-normal">
                      <input type="checkbox" name="sponsors" value={track} />
                      <span>{track}</span>
                    </label>
                  ))}
                </fieldset>
              )}
              <label>
                Table number
                <select name="table_number" required defaultValue="">
                  <option value="">Select an available table</option>
                  {available.map((t) => (
                    <option key={t.table_number} value={t.table_number}>
                      {t.table_number} · {buildingName(rooms.find((r) => r.id === t.room_id)!.building_id)} ·{" "}
                      {roomName(t.room_id)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Description (optional)
                <textarea name="description" rows={3} />
              </label>
            </>
          )}
          {formError && (
            <p role="alert" className="text-red-800">
              {formError}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" disabled={saving} onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button disabled={saving} className="primary">
              {saving ? "Saving…" : actions[action]}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
