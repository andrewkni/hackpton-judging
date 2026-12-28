"use client";

import { useEffect, useState } from "react";
import { api } from "../../../lib/api";

type TeamResult = {
  id: string;
  name: string;
  main_track: string | null;
  table: number | null;
  status: string;
  submitted: number;
  points: number;
};
type Dashboard = { teams: TeamResult[] };
type ScoredTeam = TeamResult & { reviews: number; complete: boolean; score: number };

function formatScore(score: number) {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

export default function FinalistSelection({ base }: { base: string }) {
  const [dashboard, setDashboard] = useState<Dashboard>();
  const [selectedTrack, setSelectedTrack] = useState("");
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
    void load();
    const interval = window.setInterval(load, 5000);
    return () => { active = false; window.clearInterval(interval); };
  }, [base, refresh]);

  const teams = dashboard?.teams.filter(team => team.status === "active" || team.status === "paused") ?? [];
  const tracks = Array.from(new Set(teams.map(team => team.main_track?.trim()).filter((track): track is string => !!track)))
    .sort((left, right) => left.localeCompare(right));
  const track = tracks.includes(selectedTrack) ? selectedTrack : tracks[0] ?? "";
  const rows: ScoredTeam[] = teams.filter(team => team.main_track?.trim() === track).map(team => {
    const reviews = Math.min(team.submitted, 3);
    const complete = reviews === 3;
    return {
      ...team,
      reviews,
      complete,
      score: complete ? team.points : reviews ? team.points / reviews * 3 : 0,
    };
  }).sort((left, right) => right.score - left.score || left.name.localeCompare(right.name));

  return <section className="grid min-w-0 gap-3 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2>Finalist selection</h2>
        <p>Teams are ordered by total points. Incomplete teams use their current average projected across three reviews.</p>
      </div>
      <button type="button" onClick={() => setRefresh(value => value + 1)}>Refresh results</button>
    </div>
    {error && <p role="alert" className="text-red-800!">{error}</p>}
    {!dashboard && !error && <p role="status">Loading finalist results…</p>}
    {dashboard && <>
      {!tracks.length ? <p>No main track categories found.</p> : <>
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Main track categories">
          {tracks.map(category => <button key={category} type="button" role="tab"
            aria-selected={track === category} onClick={() => setSelectedTrack(category)}
            className={track === category ? "primary" : ""}>{category}</button>)}
        </div>
        <p className="text-sm">Incomplete teams are highlighted. Their projected score is current points per completed review × 3; no reviews projects to 0.</p>
        <div className="min-w-0 overflow-x-auto">
          <table className="w-full table-fixed" aria-label={`${track} finalist standings`}>
            <colgroup><col style={{ width: "50%" }}/><col style={{ width: "14%" }}/><col style={{ width: "16%" }}/><col style={{ width: "20%" }}/></colgroup>
            <thead><tr>
              <th scope="col" className="whitespace-normal!">Project</th>
              <th scope="col" className="whitespace-normal!">Table</th>
              <th scope="col" className="whitespace-normal!">Reviews</th>
              <th scope="col" className="whitespace-normal!">Points</th>
            </tr></thead>
            <tbody>
              {rows.map(team => <tr key={team.id} className={team.complete ? "" : "bg-amber-50"}>
                <td style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>
                  <strong>{team.name}</strong>
                  {!team.complete && <span className="ml-2 inline-block rounded-full bg-amber-200 px-2 py-0.5 text-xs font-semibold text-amber-950">
                    Incomplete
                  </span>}
                </td>
                <td>{team.table ?? "Unassigned"}</td>
                <td>{team.reviews} / 3</td>
                <td>
                  <strong>{formatScore(team.score)}</strong>
                  {!team.complete && <span className="ml-2 text-xs font-semibold text-amber-900">Projected</span>}
                </td>
              </tr>)}
            </tbody>
          </table>
          {!rows.length && <p className="p-4 text-center">No active teams are in this track.</p>}
        </div>
      </>}
    </>}
  </section>;
}
