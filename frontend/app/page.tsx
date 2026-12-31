import AboutApp from "./AboutApp";
import Link from "next/link";

const backgroundSlides = [
  "/images/login-background/login-01.jpg",
  "/images/login-background/login-02.jpg",
  "/images/login-background/login-03.jpg",
  "/images/login-background/login-04.jpg",
  "/images/login-background/login-05.jpg",
  "/images/login-background/login-06.jpg",
];

export default function Home() {
  return (
    <main className="relative isolate grid min-h-dvh place-items-center overflow-hidden py-8">
      <div className="login-background fixed inset-0 z-0" aria-hidden="true">
        {backgroundSlides.map((image, index) => (
          <div
            key={image}
            className="login-background-slide absolute inset-0 bg-cover bg-center"
            style={{ backgroundImage: `url("${image}")`, animationDelay: `${index * 6}s` }}
          />
        ))}
        <div className="login-background-shade absolute inset-0" />
      </div>
      <section className="login-card route-transition relative z-10 w-[min(92%,36rem)] p-7 sm:p-10">
        <img src="/images/hackprinceton-logo.png" width="56" height="56" alt="" className="mb-4" />
        <h1>HackPrinceton Judging</h1>
        <p className="mt-3">Set up your hackathon, check in judges, and run judging from one workspace.</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link className="primary rounded-lg px-5 py-3 text-sm font-semibold" href="/judge">
            Judge sign-in
          </Link>
          <Link className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold" href="/admin/events">
            Organizer sign-in
          </Link>
        </div>
        <AboutApp />
        <footer className="mt-5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-slate-300/70 pt-3 text-[11px] leading-relaxed text-slate-600">
          <span>
            Developed by{" "}
            <a
              className="whitespace-nowrap underline underline-offset-2 hover:text-orange-800"
              href="https://www.linkedin.com/in/andrew-ni-9aa199321/"
              target="_blank"
              rel="noreferrer"
            >
              Andrew Ni
            </a>{" "}
            and the HackPrinceton team
          </span>
          <a
            className="whitespace-nowrap underline underline-offset-2 hover:text-orange-800"
            href="https://github.com/andrewkni/hackpton-judging"
            target="_blank"
            rel="noreferrer"
          >
            Source code
          </a>
        </footer>
      </section>
    </main>
  );
}
