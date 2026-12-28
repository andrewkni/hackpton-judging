import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { api, type JudgingEvent } from "../../../lib/api";

export default function HackathonSettings({ event, onSaved }: {
  event: JudgingEvent; onSaved: (updated: JudgingEvent) => void;
}) {
  const [name, setName] = useState(event.name);
  const [limit, setLimit] = useState(String(event.max_batches_per_judge));
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const batches = Number(limit);
  const [reviews, setReviews] = useState(String(event.target_reviews_per_team));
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
    || target !== event.target_reviews_per_team;
  const perJudge = batches * size;
  const required = (counts?.active_teams ?? 0) * target;
  const capacity = (counts?.staffed_judges ?? 0) * perJudge;
  const minimum = Math.max(target, Math.ceil(required / perJudge));
  const live = event.status === "live";
  const closed = event.status === "closed";

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (closed || !dirty || !name.trim() || !valid || saving) return;
    setSaving(true);
    setError("");
    try {
      const updated = await api<JudgingEvent>("/" + event.id + "/settings", {
        name: name.trim(), max_batches_per_judge: batches,
        target_reviews_per_team: target,
      }, "PATCH");
      onSaved(updated);
      setName(updated.name);
      setLimit(String(updated.max_batches_per_judge));
      setReviews(String(updated.target_reviews_per_team));
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return <section>
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-4">
      <h2>Hackathon settings</h2>
      <p>Event ID <strong className="font-mono">{event.join_code}</strong></p>
    </div>
    <form onSubmit={save} onChange={() => { setSaved(false); setError(""); }}>
      <fieldset disabled={closed || saving} className="grid min-w-0 gap-5 p-5">
        <label>Hackathon name
          <input required maxLength={100} value={name} onChange={e => setName(e.target.value)}/>
        </label>
        <div className="grid gap-4 sm:grid-cols-2 [&_label]:content-end">
          <label>Max batches per judge
            <input type="number" required min={1} max={2147483647} value={limit} onChange={e => setLimit(e.target.value)}/>
          </label>
          <label>Target reviews per team
            <input type="number" required min={1} max={2147483647} value={reviews} onChange={e => setReviews(e.target.value)}/>
          </label>
        </div>
        <div>
          <p><strong>5 projects per batch. Only the top 3 earn points.</strong> · 1st gets 3 points · 2nd gets 2 · 3rd gets 1</p>
          {!valid && <p className="mt-2 text-red-800!">Enter positive whole numbers for both limits.</p>}
          {live && <p className="mt-2">New assignments use the updated limits. Judges can finish their current batches, and all submitted reviews still count.</p>}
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
        {!closed && <button className="primary" disabled={saving || !dirty || !valid || !name.trim()}>
          {saving ? "Saving…" : "Save changes"}
        </button>}
        {saved && <p role="status" className="text-green-800!">Settings saved</p>}
        {error && <p role="alert" className="text-red-800!">{error}</p>}
        {!dirty && <Link href="/admin/setup/venues" scroll={false} className="ml-auto text-sm font-semibold underline underline-offset-4">Venues &amp; tables →</Link>}
      </div>
    </form>
  </section>;
}
