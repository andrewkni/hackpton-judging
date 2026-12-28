import Link from "next/link";

export default function Home() {
  return <main className="wrap grid min-h-dvh place-items-center py-8">
    <section className="w-full max-w-xl p-7 sm:p-10">
      <img src="/images/hackprinceton-logo.png" width="56" height="56" alt="" className="mb-4"/>
      <h1>HackPrinceton Judging</h1>
      <p className="mt-3">Set up your hackathon, check in judges, and run judging from one workspace.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <Link className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold" href="/admin/setup">Log in</Link>
        <Link className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold" href="/judge">Judge sign-in</Link>
      </div>
    </section>
  </main>;
}
