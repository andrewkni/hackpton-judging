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

export const JUDGE_POLL_MS = 30_000;
