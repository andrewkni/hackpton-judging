import type { ReactNode } from "react";

export default function JudgeWorkspace({
  title,
  eventName,
  judgeName,
  onSignOut,
  signOutDisabled = false,
  children,
}: {
  title: string;
  eventName?: string;
  judgeName?: string;
  onSignOut?: () => void;
  signOutDisabled?: boolean;
  children: ReactNode;
}) {
  return (
    <section className="grid gap-2 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1>{title}</h1>
          {eventName && judgeName && (
            <p>
              {eventName} · {judgeName}
            </p>
          )}
        </div>
        {onSignOut && (
          <button type="button" onClick={onSignOut} disabled={signOutDisabled}>
            Sign out
          </button>
        )}
      </div>
      {children}
    </section>
  );
}
