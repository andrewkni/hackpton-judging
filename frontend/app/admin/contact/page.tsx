import Link from "next/link";

export default function Contact() {
  return <main className="wrap relative z-10 py-7">
    <h1 className="mb-5">Contact</h1>
    <section className="grid justify-items-start gap-3 p-6">
      <h2>HackPrinceton team</h2>
      <p>For judging questions or help with the app, include your event name and the step where you need help.</p>
      <a className="primary rounded-lg px-4 py-3 text-sm font-semibold" href="mailto:team@hackprinceton.com?subject=HackPrinceton%20Judging">team@hackprinceton.com</a>
      <Link className="mt-2 text-sm font-semibold underline underline-offset-4" href="/admin/how-to-use">How to use the judging app</Link>
    </section>
  </main>;
}
