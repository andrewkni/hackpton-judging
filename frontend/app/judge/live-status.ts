export const judgeStatus: Record<string, string> = {
  setup: "Waiting for judging to start",
  live: "Ready",
  closed: "Judging is closed",
  ready: "Ready for a batch",
  judging: "Judging",
  paused: "Paused",
  not_checked_in: "Not checked in",
  needs_building: "No building assigned",
  building_complete: "Building coverage complete",
  workload_limit: "Batch limit reached",
  awaiting_submissions: "Awaiting submissions",
  waiting: "Waiting for teams",
  insufficient_teams: "Not enough eligible teams",
};

export function judgePollDelay(view?: { status: string; paused: boolean }) {
  if (!view || view.paused) return 10_000;
  // Closed events can reopen and completed judges can be reassigned.
  return ["judging", "closed", "building_complete", "workload_limit"].includes(view.status) ? 30_000 : 10_000;
}
