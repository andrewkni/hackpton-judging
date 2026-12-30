type Result = { name: string; points: number; submitted: number };

export function rankTeams<T extends Result>(teams: T[]) {
  return teams
    .map((team) => ({
      ...team,
      average: team.submitted ? team.points / team.submitted : null,
    }))
    .sort((a, b) => (b.average ?? -1) - (a.average ?? -1) || a.name.localeCompare(b.name));
}
