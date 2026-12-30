"use client";

import { useEffect, useState } from "react";
import { rankTeams } from "../../../lib/standings";
import { api } from "../../../lib/api";
import { pollWhileVisible } from "../../../lib/polling";

type TeamResult = {
  id: string;
  name: string;
  main_track: string | null;
  table: number | null;
  status: string;
  submitted: number;
  points: number;
};
type Dashboard = { target_reviews_per_team: number; teams: TeamResult[] };
export default function FinalistSelection({ base }: { base: string }) {
  const [dashboard, setDashboard] = useState<Dashboard>();
  const [selectedTrack, setSelectedTrack] = useState<string>();
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const result = await api<Dashboard>(base + "/live/dashboard");
        if (active) {
          setDashboard(result);
          setError("");
        }
      } catch (err) {
        if (active) setError((err as Error).message);
      } finally {
        loading = false;
      }
    }
    const stopPolling = pollWhileVisible(load, 5000);
    return () => {
      active = false;
      stopPolling();
    };
  }, [base, refresh]);

  const teams = dashboard?.teams.filter((team) => team.status === "active" || team.status === "paused") ?? [];
  const tracks = Array.from(new Set(teams.map((team) => team.main_track?.trim() ?? ""))).sort(
    (left, right) => Number(!left) - Number(!right) || left.localeCompare(right),
  );
  const track = selectedTrack !== undefined && tracks.includes(selectedTrack) ? selectedTrack : (tracks[0] ?? "");
  const rows = rankTeams(teams.filter((team) => (team.main_track?.trim() ?? "") === track));
  const target = dashboard?.target_reviews_per_team ?? 0;
  const complete = rows.filter((team) => team.submitted >= target).length;

  return (
    <section className="grid min-w-0 gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2>Finalist selection</h2>
          <p>Ranked by average points per submitted review, out of 3.</p>
        </div>
        <button type="button" onClick={() => setRefresh((value) => value + 1)}>
          Refresh results
        </button>
      </div>
      {error && (
        <p role="alert" className="text-red-800!">
          {error}
        </p>
      )}
      {!dashboard && !error && <p role="status">Loading finalist results…</p>}
      {dashboard && (
        <>
          {!tracks.length ? (
            <p>No main track categories found.</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-2" role="tablist" aria-label="Main track categories">
                {tracks.map((category) => (
                  <button
                    key={category}
                    type="button"
                    role="tab"
                    aria-selected={track === category}
                    onClick={() => setSelectedTrack(category)}
                    className={track === category ? "primary" : ""}
                  >
                    {category || "No track assigned"}
                  </button>
                ))}
              </div>
              <p className="text-sm">
                {complete} of {rows.length} teams met the review target. Teams without reviews appear last.
              </p>
              <div className="team-roster min-w-0">
                <table
                  className="roster-table w-full"
                  aria-label={`${track || "No track assigned"} finalist standings`}
                >
                  <colgroup>
                    <col style={{ width: "50%" }} />
                    <col style={{ width: "14%" }} />
                    <col style={{ width: "16%" }} />
                    <col style={{ width: "20%" }} />
                  </colgroup>
                  <thead>
                    <tr>
                      <th scope="col" className="whitespace-normal!">
                        Project
                      </th>
                      <th scope="col" className="whitespace-normal!">
                        Table
                      </th>
                      <th scope="col" className="whitespace-normal!">
                        Reviews
                      </th>
                      <th scope="col" className="whitespace-normal!">
                        Avg. points
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((team) => (
                      <tr key={team.id} className={team.submitted >= target ? "" : "bg-amber-50"}>
                        <td className="table-project">
                          <strong>{team.name}</strong>
                          {team.submitted < target && (
                            <span className="ml-2 inline-block rounded-full bg-amber-200 px-2 py-0.5 text-xs font-semibold text-amber-950">
                              Incomplete
                            </span>
                          )}
                        </td>
                        <td>
                          <span className="roster-label">Table</span>
                          {team.table ?? "Unassigned"}
                        </td>
                        <td>
                          <span className="roster-label">Reviews</span>
                          {team.submitted} / {target}
                        </td>
                        <td>
                          <span className="roster-label">Avg. points</span>
                          <strong>{team.average === null ? "—" : team.average.toFixed(2)}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!rows.length && <p className="p-4 text-center">No active teams are in this track.</p>}
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
