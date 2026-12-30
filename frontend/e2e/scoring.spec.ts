import { expect, test, type Page } from "@playwright/test";
import { createEvent, signIn } from "./organizer";

async function startScoring(page: Page) {
  await signIn(page);
  await createEvent(page);
  const base = "/api/events/" + (await page.getByLabel("Current event").inputValue());
  async function post(path: string, data: object = {}) {
    const response = await page.request.post(base + path, { data });
    await expect(response).toBeOK();
    return response;
  }

  await expect(
    await page.request.patch(base + "/settings", {
      data: { target_reviews_per_team: 2, main_tracks: ["Open", "Research"] },
    }),
  ).toBeOK();
  const building = await (await post("/buildings", { name: "Campus" })).json();
  const room = await (await post("/buildings/" + building.id + "/rooms", { name: "Hall" })).json();
  await post("/rooms/" + room.id + "/tables", [1, 2, 3, 4, 5]);
  const projects = ["Atlas", "Beacon", "Compass", "Delta", "Echo"];
  for (const [index, project_name] of projects.entries()) {
    await post("/teams", {
      project_name,
      room_id: room.id,
      table_number: index + 1,
      main_track: index < 3 ? "Open" : "Research",
    });
  }

  async function addJudge(name: string) {
    const judge = await (await post("/judges", { name, building_id: building.id, checked_in: true })).json();
    await post("/judges/" + judge.id + "/access-code");
    return async (podium: string[]) => {
      const path = "/live/judges/" + judge.id;
      const { attempt } = await (await post(path + "/batch")).json();
      // Ballot positions are one-based and assignment order can vary.
      const names = attempt.projects.map((project: { name: string }) => project.name) as string[];
      expect([...names].sort()).toEqual(projects);
      await post(path + "/batches/" + attempt.id + "/submit", {
        version: attempt.version,
        outcomes: names.map((name) => (name === "Echo" ? "absent" : "evaluated")),
        ranking: podium.map((name) => names.indexOf(name) + 1),
      });
    };
  }
  const alex = await addJudge("Alex Judge");
  const sam = await addJudge("Sam Judge");
  await post("/live/start");
  return { alex, sam };
}

async function standings(page: Page, track: string, expected: [name: string, reviews: number, average: string][]) {
  await page.getByRole("tab", { name: track, exact: true }).click();
  const rows = page.getByRole("table", { name: track + " finalist standings" }).locator("tbody tr");
  const complete = expected.filter(([, reviews]) => reviews === 2).length;
  await expect(page.getByText(complete + " of " + expected.length + " teams met the review target")).toBeVisible({
    timeout: 15000,
  });
  await expect(rows.locator("td:first-child strong")).toHaveText(expected.map(([name]) => name));
  for (const [index, [, reviews, average]] of expected.entries()) {
    const row = rows.nth(index);
    await expect(row.locator("td").nth(2)).toContainText(reviews + " / 2");
    await expect(row.locator("td:last-child strong")).toHaveText(average);
    await expect(row.getByText("Incomplete")).toHaveCount(reviews < 2 ? 1 : 0);
  }
}

test("finalist standings reflect absences and audited corrections after judging closes", async ({ page }) => {
  const { alex, sam } = await startScoring(page);
  await alex(["Compass", "Atlas", "Beacon"]);
  await page.getByRole("link", { name: "Finalist selection" }).click();
  // An unranked review scores zero. The first absence earns no review at all.
  await standings(page, "Research", [
    ["Delta", 1, "0.00"],
    ["Echo", 0, "—"],
  ]);
  await sam(["Atlas", "Beacon", "Compass"]);
  // Wait for the open standings to pick up the second ballot without a reload.
  await standings(page, "Research", [
    ["Delta", 2, "0.00"],
    ["Echo", 1, "0.00"],
  ]);

  await page.getByRole("link", { name: "Live judging" }).click();
  await page.getByRole("button", { name: "End judging" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "End judging" }).click();
  await standings(page, "Open", [
    ["Atlas", 2, "2.50"],
    ["Compass", 2, "2.00"],
    ["Beacon", 2, "1.50"],
  ]);

  await page.getByRole("link", { name: /Judging closed|Live judging/ }).click();
  const log = page.getByRole("button", { name: "Batch log" });
  await log.click();
  const batch = page.getByRole("list", { name: "Batch log" }).getByRole("listitem").filter({ hasText: "Alex Judge" });
  const view = batch.getByRole("button", { name: "View batch" });
  await view.click();
  await dialog.getByRole("button", { name: "Edit batch" }).click();
  await dialog.getByLabel("Outcome for Atlas").selectOption("absent");
  const review = dialog.getByRole("button", { name: "Review changes" });
  await expect(review).toBeDisabled();
  await dialog.getByLabel("Rank for Delta").selectOption("1");
  const reason = "Judge confirmed Delta won and Atlas was absent";
  await dialog.getByLabel(/Reason for correction/).fill(reason);
  await review.click();
  const changes = [
    "Atlas · #2 (2 pts) → Absent",
    "Delta · Evaluated (0 pts) → #1 (3 pts)",
    "Compass · #1 (3 pts) → #2 (2 pts)",
  ];
  for (const line of changes) await expect(dialog.getByText(line)).toBeVisible();
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(dialog.getByText("Correction history (1)")).toBeVisible();

  await page.reload();
  await log.click();
  await expect(batch.getByText("Edited")).toBeVisible();
  await view.click();
  await dialog.getByText("Correction history (1)").click();
  await expect(dialog.getByText(reason, { exact: false })).toBeVisible();
  for (const line of changes) await expect(dialog.getByText(line)).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await page.getByRole("link", { name: "Finalist selection" }).click();
  // Atlas keeps only Sam's first place. Beacon and Compass tie at 3 points over two reviews.
  await standings(page, "Open", [
    ["Atlas", 1, "3.00"],
    ["Beacon", 2, "1.50"],
    ["Compass", 2, "1.50"],
  ]);
  await standings(page, "Research", [
    ["Delta", 2, "1.50"],
    ["Echo", 1, "0.00"],
  ]);
});
