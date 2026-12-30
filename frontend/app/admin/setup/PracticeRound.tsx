import { useEffect, useState } from "react";
import { api, type Named } from "../../../lib/api";
import { pollWhileVisible } from "../../../lib/polling";

type Progress = "not_started" | "in_progress" | "submitted";
type Round = {
  open: boolean;
  can_manage: boolean;
  event_id: string;
  judges: (Named & {
    building_id: string | null;
    checked_in: boolean;
    progress: Progress;
  })[];
};
const progressLabels: Record<Progress, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  submitted: "Submitted",
};

export default function PracticeRound({ base, buildings }: { base: string; buildings: Named[] }) {
  const path = base + "/practice/organizer";
  const [round, setRound] = useState<Round>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (busy) return;
    let active = true;
    function refresh() {
      return api<Round>(path)
        .then((value) => {
          if (active) {
            setRound(value);
            setError("");
          }
        })
        .catch((err) => {
          if (active) setError(err.message);
        });
    }
    const stopPolling = pollWhileVisible(refresh, 5000);
    return () => {
      active = false;
      stopPolling();
    };
  }, [path, busy]);

  async function setOpen(open: boolean) {
    setBusy(true);
    setError("");
    try {
      setRound(await api<Round>(path, { open }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const link = typeof window === "undefined" ? "" : window.location.origin + "/judge";
  const completed = round?.judges.filter((judge) => judge.progress === "submitted").length ?? 0;

  return (
    <section className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2>Practice round</h2>
          {round && (
            <p>
              {round.open ? "Open" : "Closed"} · {completed} submitted
            </p>
          )}
        </div>
        {round?.can_manage && (
          <button type="button" disabled={busy} onClick={() => void setOpen(!round.open)}>
            {round.open ? "Close practice" : "Open practice"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-3 text-red-800!">
          {error}
        </p>
      )}
      {round && (
        <>
          <ul className="mt-4 divide-y divide-slate-200 border-t border-slate-200">
            {round.judges.map((judge) => {
              const issues = [!judge.checked_in && "Not checked in", !judge.building_id && "No building"]
                .filter(Boolean)
                .join(" · ");
              return (
                <li className="flex flex-wrap items-center justify-between gap-2 py-3" key={judge.id}>
                  <div>
                    <strong>{judge.name}</strong>
                    <p>{buildings.find((building) => building.id === judge.building_id)?.name}</p>
                    {issues && <p className="text-amber-900!">{issues}</p>}
                  </div>
                  <span className="rounded bg-slate-100 px-2 py-1 text-sm">{progressLabels[judge.progress]}</span>
                </li>
              );
            })}
          </ul>
          {!round.judges.length && <p className="mt-3">Add judges in Step 3 to get started.</p>}
          <div className="mt-5 flex flex-wrap items-end gap-2 border-t border-slate-200 pt-4">
            <label className="min-w-0 grow">
              Judge sign-in page
              <input readOnly value={link} onFocus={(event) => event.target.select()} />
            </label>
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(link);
                  setNotice("Practice link copied.");
                } catch {
                  setNotice("Select the practice link and copy it.");
                }
              }}
            >
              Copy link
            </button>
          </div>
          <p className="mt-2">
            Event ID <strong className="font-mono">{round.event_id}</strong>. Issue each judge a personal code from
            Judges &amp; check-in.
          </p>
          {notice && (
            <p className="mt-2" role="status">
              {notice}
            </p>
          )}
        </>
      )}
    </section>
  );
}
