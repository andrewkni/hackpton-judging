type Batch = { id: string; assigned_at: string; resolved: number; size: number };
export type Judge = {
  id: string;
  name: string;
  building: string | null;
  paused: boolean;
  checked_in: boolean;
  status: string;
  completed_batches: number;
  batch_limit: number;
  batch: Batch | null;
};
export type Team = {
  id: string;
  name: string;
  building: string | null;
  table: number | null;
  status: string;
  availability: string;
  submitted: number;
  absences: number;
  pending: number;
  points: number;
};
export type Dashboard = {
  target_reviews_per_team: number;
  event_status: string;
  server_time: string;
  judges: Judge[];
  teams: Team[];
};
export type BatchEntry = {
  id: string;
  judge_name: string;
  assigned_at: string;
  ended_at: string | null;
  edited: boolean;
  batch_number: number;
  projects: { name: string; table: number | null }[];
  state: "active" | "submitted" | "abandoned";
  notes: string;
  organizer_entered: boolean;
};
export const batchState = { active: "In progress", submitted: "Submitted", abandoned: "Abandoned" };

export const teamAvailability: Record<string, string> = {
  active: "Active",
  available: "Available",
  paused: "Paused",
  withdrawn: "Withdrawn",
  unassigned: "No table",
  complete: "Fully reviewed",
  absent_held: "Absent · held",
  reserved: "Reserved",
  at_capacity: "At capacity",
};

export function filterDashboard(
  dashboard: Dashboard | undefined,
  log: BatchEntry[] | undefined,
  query: string,
  oldestFirst: boolean,
  judgeStatus: Record<string, string>,
) {
  const term = query.trim().toLowerCase();
  const judges =
    dashboard?.judges.filter((judge) =>
      [judge.name, judge.building, judgeStatus[judge.status], judge.paused ? "Paused" : ""].some((value) =>
        value?.toLowerCase().includes(term),
      ),
    ) ?? [];
  if (oldestFirst) {
    judges.sort(
      (left, right) =>
        (left.batch ? Date.parse(left.batch.assigned_at) : Infinity) -
          (right.batch ? Date.parse(right.batch.assigned_at) : Infinity) || left.name.localeCompare(right.name),
    );
  }
  const teams =
    dashboard?.teams.filter((team) =>
      [team.name, team.building, String(team.table ?? ""), teamAvailability[team.availability]].some((value) =>
        value?.toLowerCase().includes(term),
      ),
    ) ?? [];
  const batches = log?.filter((entry) =>
    [
      entry.judge_name,
      entry.notes,
      batchState[entry.state],
      ...entry.projects.map((project) => `${project.name} Table ${project.table ?? ""}`),
    ].some((value) => value.toLowerCase().includes(term)),
  );

  return { judges, teams, batches };
}

export function summarizeDashboard(dashboard?: Dashboard) {
  const activeTeams = dashboard?.teams.filter((team) => team.status === "active") ?? [];
  const submitted = activeTeams.reduce((sum, team) => sum + team.submitted, 0);
  const pendingReviews = activeTeams.reduce((sum, team) => sum + team.pending, 0);
  const target = dashboard?.target_reviews_per_team ?? 0;
  const totalReviews = activeTeams.length * target;
  // Surplus reviews after a target change cannot make up for another team's shortfall.
  const covered = activeTeams.reduce((sum, team) => sum + Math.min(team.submitted, target), 0);
  const reviewProgress = totalReviews ? Math.floor((covered * 1000) / totalReviews) / 10 : 0;
  const progressLabel =
    submitted === covered
      ? `${submitted} / ${totalReviews} reviews done`
      : `${submitted} reviews submitted · ${totalReviews - covered} still needed`;
  const activeBatches = dashboard?.judges.filter((judge) => judge.batch).length ?? 0;
  const fullyReviewed = activeTeams.filter((team) => team.submitted >= target).length;
  const overallCompletion = activeTeams.length ? Math.round((fullyReviewed / activeTeams.length) * 100) : 0;
  const buildingProgress = Array.from(
    activeTeams
      .reduce((groups, team) => {
        const name = team.building ?? "Unassigned";
        const group = groups.get(name) ?? { total: 0, completed: 0 };
        group.total += 1;
        if (team.submitted >= target) group.completed += 1;
        groups.set(name, group);
        return groups;
      }, new Map<string, { total: number; completed: number }>())
      .entries(),
  )
    .map(([name, counts]) => ({ name, ...counts, percent: Math.round((counts.completed / counts.total) * 100) }))
    .sort((left, right) => left.name.localeCompare(right.name));

  return {
    target,
    activeTeamCount: activeTeams.length,
    fullyReviewed,
    overallCompletion,
    buildingProgress,
    pendingReviews,
    progressLabel,
    reviewProgress,
    activeBatches,
  };
}
