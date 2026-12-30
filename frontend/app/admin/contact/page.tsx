import Link from "next/link";

export default function Contact() {
  return (
    <main className="admin-page wrap relative z-10 py-7">
      <h1 className="mb-2">Contact</h1>
      <section className="p-6 sm:p-8">
        <h2 className="mb-1">Contact details</h2>
        <p className="mb-5">For help with the judging app, please feel free to reach out to me!</p>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <a
            className="group grid content-start gap-2 rounded-xl border border-slate-200 p-4 transition-colors hover:border-orange-300 hover:bg-orange-50/50"
            href="mailto:an0932@princeton.edu"
          >
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Email</span>
            <span className="wrap-anywhere font-semibold text-slate-900 underline decoration-slate-300 underline-offset-4 group-hover:decoration-orange-500">
              an0932@princeton.edu
            </span>
          </a>
          <a
            className="group grid content-start gap-2 rounded-xl border border-slate-200 p-4 transition-colors hover:border-orange-300 hover:bg-orange-50/50"
            href="https://github.com/andrewkni"
            target="_blank"
            rel="noreferrer"
          >
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">GitHub</span>
            <span className="wrap-anywhere font-semibold text-slate-900 underline decoration-slate-300 underline-offset-4 group-hover:decoration-orange-500">
              github.com/andrewkni
            </span>
          </a>
          <a
            className="group grid content-start gap-2 rounded-xl border border-slate-200 p-4 transition-colors hover:border-orange-300 hover:bg-orange-50/50"
            href="https://www.linkedin.com/in/andrew-ni-9aa199321/"
            target="_blank"
            rel="noreferrer"
          >
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">LinkedIn</span>
            <span className="wrap-anywhere font-semibold text-slate-900 underline decoration-slate-300 underline-offset-4 group-hover:decoration-orange-500">
              andrew-ni-9aa199321
            </span>
          </a>
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <a
            className="group grid content-start gap-2 rounded-xl border border-slate-200 p-4 transition-colors hover:border-orange-300 hover:bg-orange-50/50"
            href="mailto:team@hackprinceton.com"
          >
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">HackPrinceton team</span>
            <span className="wrap-anywhere font-semibold text-slate-900 underline decoration-slate-300 underline-offset-4 group-hover:decoration-orange-500">
              team@hackprinceton.com
            </span>
          </a>
        </div>
        <Link className="mt-6 inline-block text-sm font-semibold underline underline-offset-4" href="/admin/how-to-use">
          Read the judging app instructions
        </Link>
      </section>
    </main>
  );
}
