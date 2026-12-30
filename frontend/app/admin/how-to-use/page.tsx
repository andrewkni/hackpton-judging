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
    "Import a CSV with Name and Email columns or add judges individually. Generate personal codes and give each judge their own code privately. Check judges in as they arrive, then assign buildings.",
  ],
  [
    "Teams & Devpost",
    "/teams",
    "After submissions close, preview the Devpost CSV and check the tracks. Importing replaces the current roster and table assignments. Assign table numbers, review the placements and save.",
  ],
  [
    "Practice round",
    "/practice",
    "Open practice and share the judge sign-in link and event ID. Each judge enters their personal code and submits a practice batch. Close practice before live judging.",
  ],
  [
    "Live judging",
    "/live",
    "Resolve the readiness blockers and start judging. Monitor progress by building, check time on batch for judges who need help, and use the batch log to correct submissions. End judging when reviews are complete.",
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
              </div>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
