import { useState } from "react";

export default function ExportSpreadsheet({ eventId, disabled }: { eventId: string; disabled: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/events/" + eventId + "/export.xlsx", { cache: "no-store" });
      if (!response.ok) {
        const { detail } = await response.json().catch(() => ({}));
        throw new Error(typeof detail === "string" ? detail : "Could not export the spreadsheet. Try again.");
      }
      const link = document.createElement("a");
      link.download = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] ?? "Judging.xlsx";
      link.href = URL.createObjectURL(await response.blob());
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button disabled={disabled || busy} onClick={download} type="button">
        {busy ? "Exporting…" : "Export spreadsheet"}
      </button>
      {error && (
        <p role="alert" className="w-full text-red-800!">
          {error}
        </p>
      )}
    </>
  );
}
