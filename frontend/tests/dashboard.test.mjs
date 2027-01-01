import assert from "node:assert/strict";
import test from "node:test";
import { filterDashboard, summarizeDashboard } from "../app/admin/setup/dashboard.ts";

const dashboard = {
  target_reviews_per_team: 3,
  teams: [
    { name: "Atlas", status: "active", submitted: 5, pending: 0, building: "Hall", table: 11 },
    { name: "Beacon", status: "active", submitted: 1, pending: 2, building: null, table: 12 },
    { name: "Cross", status: "withdrawn", submitted: 3, pending: 1, building: "Hall", table: 13 },
  ],
  judges: [
    { name: "Alex", batch: null },
    { name: "Zoe", batch: { assigned_at: "2026-01-01" } },
    { name: "Ben", batch: { assigned_at: "2026-01-01" } },
  ],
};

test("coverage caps each active team's credit and truncates the percentage", () => {
  const result = summarizeDashboard(dashboard);
  assert.equal(result.reviewProgress, 66.6);
  assert.equal(result.progressLabel, "6 reviews submitted · 2 still needed");
  assert.equal(result.pendingReviews, 2);
  assert.equal(result.overallCompletion, 50);
  assert.deepEqual(result.buildingProgress, [
    { name: "Hall", total: 1, completed: 1, percent: 100 },
    { name: "Unassigned", total: 1, completed: 0, percent: 0 },
  ]);
});

test("empty dashboards have zero progress", () => {
  const result = summarizeDashboard({ teams: [], judges: [], target_reviews_per_team: 3 });
  assert.equal(result.reviewProgress, 0);
  assert.equal(result.overallCompletion, 0);
  assert.deepEqual(result.buildingProgress, []);
});

test("sort active batches first, break ties by name and preserve source order", () => {
  const { judges } = filterDashboard(dashboard, undefined, "", true, {});
  assert.deepEqual(
    judges.map((judge) => judge.name),
    ["Ben", "Zoe", "Alex"],
  );
  assert.equal(dashboard.judges[0].name, "Alex");
});

test("searching by table leaves overall coverage intact", () => {
  const { teams } = filterDashboard(dashboard, undefined, " 12 ", false, {});
  assert.deepEqual(
    teams.map((team) => team.name),
    ["Beacon"],
  );
  assert.equal(summarizeDashboard(dashboard).activeTeamCount, 2);
});
