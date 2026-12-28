"use client";

import { usePathname } from "next/navigation";
import OrganizerGate from "./OrganizerGate";
import Setup from "./Setup";

export default function SetupLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return <OrganizerGate>{signOut => <>
    <Setup pathname={pathname} signOut={signOut}/>
    {children}
  </>}</OrganizerGate>;
}
