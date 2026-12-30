import Link from "next/link";

const steps = [
  [
    "Hackathon settings",
    "",
    "Name the event, set the batch limit and review target, and enter one track per line. Check track spelling before importing projects.",
  ],
  ["Venues & tables", "/venues", "Add buildings and rooms. Give each table a unique number across the event."],
  [
    "Judges & check-in",
    "/judges",
    "Import judges from a CSV or add them one at a time. Issue each judge a personal code and share it privately. Check judges in after issuing their codes, then assign buildings.",
  ],
  [
    "Teams & Devpost",
    "/teams",
    "After submissions close, preview the Devpost CSV and check the tracks. Importing replaces the current project roster and table assignments. Assign table numbers, review the placements and save.",
  ],
  [
    "Practice round",
    "/practice",
    "Use practice to make sure every judge can sign in and complete a practice batch before live judging. At the judging meeting, share the sign-in link and event ID so each judge present can log in to their judging portal. Close practice when everyone is ready.",
  ],
  [
    "Live judging",
    "/live",
    "Resolve readiness blockers and start judging. Pause a team to prevent it from receiving another review, or pause a judge to prevent them from receiving a new batch. You can abandon a judge to end their current batch immediately. Monitor batch times and make sure no judge is absent. If needed, choose View as judge to open their portal and enter scores for them. Export the spreadsheet as a last resort. Use the batch log to correct submissions, then end judging when reviews are complete.",
  ],
  [
    "Finalist selection",
    "/finalists",
    "Choose a main track to see teams ranked by average points per review. Check highlighted teams for missing reviews before choosing finalists.",
  ],
];

export default function Guide() {
  return (
    <main className="admin-page wrap relative z-10 py-7">
      <h1>Instructions</h1>
      <p className="mt-1 mb-5">
        Start by opening or creating a hackathon in{" "}
        <Link className="font-semibold underline" href="/admin/events">
          Events
        </Link>
        .
      </p>
      <section>
        <ol className="divide-y divide-slate-200">
          {steps.map(([title, path, body], index) => (
            <li key={path} className="flex gap-4 p-5">
              <span
                aria-hidden="true"
                className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-orange-50 font-bold text-orange-800"
              >
                {index + 1}
              </span>
              <div>
                <h2>
                  <Link className="hover:underline" href={"/admin/setup" + path}>
                    {title}
                  </Link>
                </h2>
                <p className="mt-1 max-w-3xl">{body}</p>
                {path === "/judges" && (
                  <div className="mt-3 max-w-3xl rounded-lg bg-slate-50 p-4 text-sm">
                    <h3 className="font-semibold">Judge CSV format</h3>
                    <p className="mt-1">
                      Use one judge per row with a <strong>Name</strong> column and an <strong>Email</strong> column.
                    </p>
                    <pre className="mt-2 overflow-x-auto rounded bg-white p-3 text-xs">{`Name,Email\nAda Lovelace,ada@example.com\nGrace Hopper,grace@example.com`}</pre>
                    <p className="mt-2">
                      Existing judges with the same email are skipped. Personal codes are issued separately after
                      import.
                    </p>
                  </div>
                )}
                {path === "/teams" && (
                  <div className="mt-3 max-w-3xl rounded-lg bg-slate-50 p-4 text-sm">
                    <h3 className="font-semibold">Devpost CSV format</h3>
                    <p className="mt-1">
                      Upload a UTF-8 Devpost project opt-in export. The importer recognizes these headers:
                    </p>
                    <ul className="mt-2 list-disc space-y-1 pl-5">
                      <li>
                        <strong>Required:</strong> Project Title (or Project Name), Submission Url (or Devpost URL /
                        Project URL), and the main track (or Main Track).
                      </li>
                      <li>
                        <strong>Optional:</strong> About The Project (or Description), Project Status, and Opt-In Prize
                        (or Sponsor Track).
                      </li>
                    </ul>
                    <p className="mt-2">
                      If a header is different, choose the matching column in the mapping section. Rows with a blank
                      status or a Submitted status are included; other statuses are skipped. Rows sharing a Devpost URL
                      are combined into one project, so list each sponsor prize on its own row. The Opt In column is
                      ignored.
                    </p>
                    <p className="mt-2">
                      Import replaces the existing project roster, sponsor entries, and table assignments. Preview
                      first, then import when the project list and tracks look right.
                    </p>
                  </div>
                )}
              </div>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
