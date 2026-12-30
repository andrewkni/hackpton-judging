import { pollWhileVisible } from "../../../lib/polling";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, type JudgingEvent } from "../../../lib/api";

function parseTracks(text: string) {
  return Array.from(
    new Set(
      text
        .split(/[\n,]/)
        .map((track) => track.trim())
        .filter(Boolean),
    ),
  );
}

type Draft = Partial<Record<"name" | "limit" | "reviews" | "mainTracks" | "sponsorTracks", string>>;

export default function HackathonSettings({
  event,
  importedMainTracks,
  importedSponsorTracks,
  onSaved,
}: {
  event: JudgingEvent;
  importedMainTracks: string[];
  importedSponsorTracks: string[];
  onSaved: (updated: JudgingEvent) => void;
}) {
  const [draft, setDraft] = useState<Draft>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  function edit(field: keyof Draft, value: string) {
    setError("");
    setDraft((previous) => ({ ...previous, [field]: value }));
  }

  const name = draft.name ?? event.name;
  const limit = draft.limit ?? String(event.max_batches_per_judge);
  const batches = Number(limit);
  const reviews = draft.reviews ?? String(event.target_reviews_per_team);
  const mainTracksText =
    draft.mainTracks ?? Array.from(new Set([...event.main_tracks, ...importedMainTracks])).join("\n");
  const sponsorTracksText =
    draft.sponsorTracks ?? Array.from(new Set([...event.sponsor_tracks, ...importedSponsorTracks])).join("\n");
  const mainTracks = parseTracks(mainTracksText);
  const sponsorTracks = parseTracks(sponsorTracksText);
  const [counts, setCounts] = useState<{ active_teams: number; staffed_judges: number }>();
  useEffect(() => {
    let active = true;
    const stop = pollWhileVisible(
      () =>
        api<{ active_teams: number; staffed_judges: number }>("/" + event.id + "/readiness")
          .then((result) => {
            if (active) setCounts(result);
          })
          .catch(() => {
            if (active) setCounts(undefined);
          }),
      5000,
    );
    return () => {
      active = false;
      stop();
    };
  }, [event.id]);

  const target = Number(reviews);
  const size = 5;
  const valid = [batches, target].every((n) => Number.isInteger(n) && n > 0 && n <= 2147483647);
  const dirty = Object.keys(draft).length > 0;
  const perJudge = batches * size;
  const required = (counts?.active_teams ?? 0) * target;
  const capacity = (counts?.staffed_judges ?? 0) * perJudge;
  const minimum = Math.max(target, Math.ceil(required / perJudge));
  const closed = event.status === "closed";
  const tracksLocked = importedMainTracks.length > 0;

  useEffect(() => {
    if (closed || saving || error || !dirty || !valid || !name.trim()) return;
    const timer = window.setTimeout(async () => {
      setSaving(true);
      try {
        const updated = await api<JudgingEvent>(
          "/" + event.id + "/settings",
          {
            name: draft.name?.trim(),
            max_batches_per_judge: draft.limit === undefined ? undefined : batches,
            target_reviews_per_team: draft.reviews === undefined ? undefined : target,
            main_tracks: draft.mainTracks === undefined ? undefined : parseTracks(draft.mainTracks),
            sponsor_tracks: draft.sponsorTracks === undefined ? undefined : parseTracks(draft.sponsorTracks),
          },
          "PATCH",
        );
        onSaved(updated);
        // Keep edits made while the request was in flight.
        setDraft((current) => {
          const next = { ...current };
          for (const field of Object.keys(draft) as (keyof Draft)[]) {
            if (current[field] === draft[field]) delete next[field];
          }
          return next;
        });
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setSaving(false);
      }
    }, 650);
    return () => window.clearTimeout(timer);
  }, [event.id, closed, saving, error, draft, dirty, valid, name, batches, target, onSaved]);

  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-4">
        <h2>Hackathon settings</h2>
        <p>
          Event ID <strong className="font-mono">{event.join_code}</strong>
        </p>
      </div>
      <form onSubmit={(event) => event.preventDefault()}>
        <fieldset disabled={closed} className="grid min-w-0 gap-5 p-5">
          <label>
            Hackathon name
            <input required maxLength={100} value={name} onChange={(e) => edit("name", e.target.value)} />
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label title={tracksLocked ? "Locked when projects are imported in Step 4" : undefined}>
              Main tracks
              <textarea
                rows={4}
                disabled={tracksLocked}
                className={tracksLocked ? "cursor-not-allowed! bg-slate-100! text-slate-500!" : ""}
                placeholder="One track per line"
                value={mainTracksText}
                onChange={(e) => edit("mainTracks", e.target.value)}
              />
              {importedMainTracks.some((track) => !mainTracks.includes(track)) && (
                <span className="text-xs font-normal text-amber-900">
                  Removed tracks are still assigned to{" "}
                  {importedMainTracks.filter((track) => !mainTracks.includes(track)).length} imported track name(s).
                  Existing teams keep their current track.
                </span>
              )}
            </label>
            <label title={tracksLocked ? "Locked when projects are imported in Step 4" : undefined}>
              Sponsor tracks
              <textarea
                rows={4}
                disabled={tracksLocked}
                className={tracksLocked ? "cursor-not-allowed! bg-slate-100! text-slate-500!" : ""}
                placeholder="One track per line"
                value={sponsorTracksText}
                onChange={(e) => edit("sponsorTracks", e.target.value)}
              />
              {importedSponsorTracks.some((track) => !sponsorTracks.includes(track)) && (
                <span className="text-xs font-normal text-amber-900">
                  Removed tracks are still assigned to imported teams. Existing teams keep their current sponsor tracks.
                </span>
              )}
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 [&_label]:content-end">
            <label>
              Max batches per judge
              <input
                type="number"
                required
                min={1}
                max={2147483647}
                value={limit}
                onChange={(e) => edit("limit", e.target.value)}
              />
            </label>
            <label>
              Target reviews per team
              <input
                type="number"
                required
                min={1}
                max={2147483647}
                value={reviews}
                onChange={(e) => edit("reviews", e.target.value)}
              />
            </label>
          </div>
          <div>{!valid && <p className="mt-2 text-red-800!">Enter positive whole numbers for both limits.</p>}</div>
          {valid && counts && counts.active_teams > 0 && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <h3 className="font-semibold">Estimated capacity</h3>
              <p className="mt-1">
                {counts.active_teams} active teams need <strong>{required.toLocaleString()} reviews</strong>.{" "}
                {counts.staffed_judges} available judges can cover up to <strong>{capacity.toLocaleString()}</strong>.
              </p>
              <p className="mt-1">
                {counts.active_teams < size
                  ? "Too few teams for a full batch."
                  : `At least ${minimum} ${minimum === 1 ? "judge" : "judges"} needed before accounting for building assignments.`}
              </p>
            </div>
          )}
        </fieldset>
        <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 px-5 py-4">
          {!closed && (
            <p role="status" className={error ? "text-red-800!" : "text-slate-600"}>
              {saving
                ? "Saving…"
                : !dirty
                  ? "Saved"
                  : error
                    ? "Couldn’t save settings"
                    : dirty && valid
                      ? "Changes will save automatically"
                      : ""}
            </p>
          )}
          {error && (
            <p role="alert" className="text-red-800!">
              {error}
            </p>
          )}
          {!dirty && (
            <Link
              href="/admin/setup/venues"
              scroll={false}
              className="ml-auto text-sm font-semibold underline underline-offset-4"
            >
              Venues &amp; tables →
            </Link>
          )}
        </div>
      </form>
    </section>
  );
}
