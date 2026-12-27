export type Named = { id: string; name: string };
export type JudgingEvent = Named & { status: string };
export type Room = Named & { building_id: string };
export type Team = {
  id: string;
  team_number: number;
  project_name: string;
  devpost_url: string | null;
  main_track: string | null;
  sponsors: string[];
  table_number: number | null;
  table_override: boolean;
  room_id: string | null;
  building_id: string | null;
};

export async function api<T>(path: string, data?: object, method?: "DELETE" | "PATCH"): Promise<T> {
  const response = await fetch("/api/events" + path, data ? {
    method: method ?? "POST",
    headers: data instanceof FormData ? undefined : { "Content-Type": "application/json" },
    body: data instanceof FormData ? data : JSON.stringify(data),
  } : { method, cache: "no-store" });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail :
      detail?.[0]?.msg ?? "Cannot reach the judging API. Check that FastAPI is running on port 8000.");
  }
  return response.json();
}

export type TableLocation = { room_id: string; table_number: number };
