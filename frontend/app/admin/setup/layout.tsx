"use client";

import { usePathname } from "next/navigation";
import Setup from "./Setup";

export default function SetupLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return <>
    <Setup roster={pathname === "/admin/setup/teams"} />
    {children}
  </>;
}
