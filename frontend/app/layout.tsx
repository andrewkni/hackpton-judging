import "@fontsource-variable/inter";
import "./globals.css";

export const metadata = { title: "HackPrinceton Judging" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
