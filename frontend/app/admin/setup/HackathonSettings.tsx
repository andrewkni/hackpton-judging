import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, type JudgingEvent } from "../../../lib/api";

export default function HackathonSettings({ event, importedMainTracks, importedSponsorTracks, onSaved }: {
  event: JudgingEvent; importedMainTracks: string[]; importedSponsorTracks: string[];
  onSaved: (updated: JudgingEvent) => void;
}) {
  const [name, setName] = useState(event.name);
  const [limit, setLimit] = useState(String(event.max_batches_per_judge));
  const [saveState, setSaveState] = useState<"saved" | "saving" | "unsaved" | "error">("saved");
  const [error, setError] = useState("");
  const batches = Number(limit);
  const [reviews, setReviews] = useState(String(event.target_reviews_per_team));
  const [mainTracksText, setMainTracksText] = useState(Array.from(new Set([...event.main_tracks, ...importedMainTracks])).join("\n"));
  const [sponsorTracksText, setSponsorTracksText] = useState(Array.from(new Set([...event.sponsor_tracks, ...importedSponsorTracks])).join("\n"));
  const mainTracks = Array.from(new Set(mainTracksText.split(/[\n,]/).map(track => track.trim()).filter(Boolean)));
  const sponsorTracks = Array.from(new Set(sponsorTracksText.split(/[\n,]/).map(track => track.trim()).filter(Boolean)));
  const [counts, setCounts] = useState<{ active_teams: number; staffed_judges: number }>();
  useEffect(() => {
    let active = true;
    api<{ active_teams: number; staffed_judges: number }>("/" + event.id + "/readiness")
      .then(result => { if (active) setCounts(result); })
      .catch(() => { if (active) setCounts(undefined); });
    return () => { active = false; };
  }, [event.id]);

  const target = Number(reviews);
  const size = 5;
  const valid = [batches, target].every(n => Number.isInteger(n) && n > 0 && n <= 2147483647);
  const dirty = name.trim() !== event.name || batches !== event.max_batches_per_judge
    || target !== event.target_reviews_per_team
    || JSON.stringify(mainTracks) !== JSON.stringify(event.main_tracks)
    || JSON.stringify(sponsorTracks) !== JSON.stringify(event.sponsor_tracks);
  const perJudge = batches * size;
  const required = (counts?.active_teams ?? 0) * target;
  const capacity = (counts?.staffed_judges ?? 0) * perJudge;
  const minimum = Math.max(target, Math.ceil(required / perJudge));
  const live = event.status === "live";
  const closed = event.status === "closed";
  const tracksLocked = importedMainTracks.length > 0;

  const latest = useRef({ name, batches, target, mainTracks, sponsorTracks });
  latest.current = { name, batches, target, mainTracks, sponsorTracks };

  useEffect(() => {
    if (closed || !dirty || !valid || !name.trim()) {
      if (!dirty) setSaveState("saved");
      else if (!closed) setSaveState("unsaved");
      return;
    }
    setSaveState("unsaved");
    const timer = window.setTimeout(async () => {
      const snapshot = { name: name.trim(), batches, target, mainTracks, sponsorTracks };
      setSaveState("saving");
      setError("");
      try {
        const updated = await api<JudgingEvent>("/" + event.id + "/settings", {
          name: snapshot.name, max_batches_per_judge: snapshot.batches,
          target_reviews_per_team: snapshot.target,
          main_tracks: snapshot.mainTracks, sponsor_tracks: snapshot.sponsorTracks,
        }, "PATCH");
        onSaved(updated);
        const current = latest.current;
        const matches = current.name.trim() === snapshot.name && current.batches === snapshot.batches
          && current.target === snapshot.target
          && JSON.stringify(current.mainTracks) === JSON.stringify(snapshot.mainTracks)
          && JSON.stringify(current.sponsorTracks) === JSON.stringify(snapshot.sponsorTracks);
        setSaveState(matches ? "saved" : "unsaved");
      } catch (err) {
        setError((err as Error).message);
        setSaveState("error");
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [event.id, closed, dirty, valid, name, batches, target, mainTracksText, sponsorTracksText, onSaved]);

  return <section>
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-4">
      <h2>Hackathon settings</h2>
      <p>Event ID <strong className="font-mono">{event.join_code}</strong></p>
    </div>
    <form onSubmit={event => event.preventDefault()}>
      <fieldset disabled={closed} className="grid min-w-0 gap-5 p-5">
        <label>Hackathon name
          <input required maxLength={100} value={name} onChange={e => setName(e.target.value)}/>
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label title={tracksLocked ? "Locked when projects are imported in Step 4" : undefined}>Main tracks
            <textarea rows={4} disabled={tracksLocked} className={tracksLocked ? "cursor-not-allowed! bg-slate-100! text-slate-500!" : ""}
              placeholder="One track per line" value={mainTracksText}
              onChange={e => setMainTracksText(e.target.value)}/>
            {importedMainTracks.some(track => !mainTracks.includes(track)) && <span className="text-xs font-normal text-amber-900">
              Removed tracks are still assigned to {importedMainTracks.filter(track => !mainTracks.includes(track)).length} imported track name(s). Existing teams keep their current track.
            </span>}
          </label>
          <label title={tracksLocked ? "Locked when projects are imported in Step 4" : undefined}>Sponsor tracks
            <textarea rows={4} disabled={tracksLocked} className={tracksLocked ? "cursor-not-allowed! bg-slate-100! text-slate-500!" : ""}
              placeholder="One track per line" value={sponsorTracksText}
              onChange={e => setSponsorTracksText(e.target.value)}/>
            {importedSponsorTracks.some(track => !sponsorTracks.includes(track)) && <span className="text-xs font-normal text-amber-900">
              Removed tracks are still assigned to imported teams. Existing teams keep their current sponsor tracks.
            </span>}
          </label>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 [&_label]:content-end">
          <label>Max batches per judge
            <input type="number" required min={1} max={2147483647} value={limit} onChange={e => setLimit(e.target.value)}/>
          </label>
          <label>Target reviews per team
            <input type="number" required min={1} max={2147483647} value={reviews} onChange={e => setReviews(e.target.value)}/>
          </label>
        </div>
        <div>
          {!valid && <p className="mt-2 text-red-800!">Enter positive whole numbers for both limits.</p>}
        </div>
        {valid && counts && counts.active_teams > 0 && <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <h3 className="font-semibold">Estimated capacity</h3>
          <p className="mt-1">{counts.active_teams} active teams need <strong>{required.toLocaleString()} reviews</strong>.
            {" "}{counts.staffed_judges} available judges can cover up to <strong>{capacity.toLocaleString()}</strong>.</p>
          <p className="mt-1">{counts.active_teams < size ? "Too few teams for a full batch." :
            `At least ${minimum} ${minimum === 1 ? "judge" : "judges"} needed before accounting for building assignments.`}</p>
        </div>}
      </fieldset>
      <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 px-5 py-4">
        {!closed && <p role="status" className={saveState === "error" ? "text-red-800!" : "text-slate-600"}>
          {saveState === "saving" ? "Saving…" : saveState === "saved" ? "Saved" : saveState === "error" ? "Couldn’t save settings" : dirty && valid ? "Changes will save automatically" : ""}
        </p>}
        {error && <p role="alert" className="text-red-800!">{error}</p>}
        {!dirty && <Link href="/admin/setup/venues" scroll={false} className="ml-auto text-sm font-semibold underline underline-offset-4">Venues &amp; tables →</Link>}
      </div>
    </form>
  </section>;
}
