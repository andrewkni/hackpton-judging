"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import OrganizerGate from "./setup/OrganizerGate";

const pages = [
  ["/admin/events", "My Events"],
  ["/admin/how-to-use", "Instructions"],
  ["/admin/contact", "Contact"],
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <OrganizerGate>
      {(signOut) => (
        <>
          <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
            <img
              src="/images/hackprinceton-sticker.png"
              alt=""
              className="absolute right-4 top-24 hidden w-40 rotate-6 opacity-[0.13] md:block xl:right-8 xl:top-28 xl:w-52"
            />
            <img
              src="/images/skateboard.png"
              alt=""
              className="absolute bottom-5 left-5 hidden h-40 w-60 -rotate-6 object-cover opacity-25 [object-position:center_50%] md:block xl:bottom-8 xl:left-8 xl:h-48 xl:w-72"
            />
            <img
              src="/images/coffeetiger.png"
              alt=""
              className="absolute bottom-5 right-5 hidden w-40 rotate-3 opacity-[0.16] md:block xl:bottom-8 xl:right-8 xl:w-52"
            />
          </div>
          <header className="fixed inset-x-0 top-0 z-20">
            <div className="wrap flex min-h-18 flex-wrap items-center justify-between gap-x-3 pt-2 md:pt-0">
              <Link
                href="/admin/setup"
                className="flex items-center gap-2 text-base font-bold tracking-tight max-[370px]:gap-1 max-[370px]:text-sm sm:text-xl"
              >
                <img
                  src="/images/hackprinceton-logo.png"
                  width="40"
                  height="40"
                  alt=""
                  className="h-9 w-9 object-contain sm:h-10 sm:w-10"
                />
                HackPrinceton Judging
              </Link>
              <nav
                aria-label="Organizer"
                className="order-last grid w-full grid-cols-3 text-center text-sm font-semibold md:order-none md:ml-auto md:flex md:w-auto md:gap-3 md:pr-4"
              >
                {pages.map(([href, title]) => (
                  <Link
                    key={href}
                    href={href}
                    aria-current={pathname === href ? "page" : undefined}
                    className="border-b-2 border-transparent py-3 text-slate-600 transition-colors duration-200 hover:text-slate-950 aria-[current=page]:border-orange-500 aria-[current=page]:text-slate-950 md:px-2"
                  >
                    {title}
                  </Link>
                ))}
              </nav>
              <button type="button" onClick={signOut}>
                Sign out
              </button>
            </div>
          </header>
          <div className="pt-28 md:pt-18">{children}</div>
        </>
      )}
    </OrganizerGate>
  );
}
