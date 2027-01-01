import { expect, test as base, type Page } from "@playwright/test";
import { addJudge, createEvent, issueCode, mapVenue, registerTeam, saved, signIn } from "./organizer";

const projects = ["Atlas", "Beacon", "Compass", "Delta", "Echo"];
const sync = { timeout: 15000 };
const test = base.extend<{ organizer: Page }>({
  organizer: async ({ browser }, runTest) => {
    const organizer = await browser.newPage();
    try {
      await signIn(organizer);
      await createEvent(organizer);
      await organizer.getByLabel("Target reviews per team").fill("1");
      await saved(organizer);
      await mapVenue(organizer, "1-5");
      await organizer.getByRole("link", { name: "Teams & Devpost" }).click();
      for (const [index, name] of projects.entries()) {
        await registerTeam(organizer, name, String(index + 1));
      }
      await organizer.getByRole("link", { name: "Judges & check-in" }).click();
      await addJudge(organizer);
      await runTest(organizer);
    } finally {
      await organizer.close();
    }
  },
});

async function openSignIn(page: Page, organizer: Page) {
  const code = await issueCode(organizer, organizer.getByRole("region", { name: "Judge roster" }));
  const eventId = await organizer
    .getByText(/^Event ID /)
    .locator("strong")
    .innerText();
  await page.goto("/");
  await page.getByRole("link", { name: "Judge sign-in" }).click();
  await page.getByLabel("Event ID").fill(eventId);
  await page.getByLabel("Personal code").fill(code);
}

async function checkIn(organizer: Page) {
  const saved = organizer.waitForResponse(
    (response) => response.request().method() === "PATCH" && response.url().includes("/judges/"),
  );
  await organizer.getByRole("checkbox", { name: "Checked in" }).check();
  expect((await saved).ok()).toBeTruthy();
}

async function startLive(organizer: Page) {
  await organizer.getByRole("link", { name: "Live judging" }).click();
  await organizer.getByRole("button", { name: "Start live judging" }).click();
  await expect(organizer.getByText(/0 \/ 5 reviews done ·/)).toBeVisible();
}

async function visit(page: Page, project: string, outcome: "Evaluated" | "Absent" = "Evaluated") {
  await page.getByRole("button", { name: outcome + " · " + project, exact: true }).click();
  await page.getByRole("button", { name: "Confirm " + outcome.toLowerCase() + " · " + project }).click();
  const item = page.getByRole("listitem").filter({ hasText: project });
  await expect(item.getByRole("status")).toContainText(outcome);
}

async function rankAndSubmit(page: Page) {
  const submit = page.getByRole("button", { name: "Submit batch" });
  await expect(submit).toBeDisabled();
  const place = (n: number) => page.getByRole("combobox", { name: "Place " + n });
  await place(1).selectOption({ label: "Compass" });
  await expect(place(2).getByRole("option", { name: "Compass" })).toHaveCount(0);
  await place(2).selectOption({ label: "Atlas" });
  await expect(submit).toBeDisabled();
  await place(3).selectOption({ label: "Beacon" });
  await submit.click();
}

test("check-in unlocks practice and completion carries over to an unscored live start", async ({ page, organizer }) => {
  await openSignIn(page, organizer);
  const enter = page.getByRole("button", { name: "Open judge portal" });
  await enter.click();
  await expect(page.getByText(/Ask the organizer to check you in/)).toBeVisible();
  await checkIn(organizer);
  await enter.click();
  await expect(page.getByText(/Practice is closed/)).toBeVisible();
  await organizer.getByRole("link", { name: "Practice round" }).click();
  await organizer.getByRole("button", { name: "Open practice" }).click();
  await expect(page.getByRole("heading", { name: "Visits" })).toBeVisible(sync);
  for (const name of projects) await visit(page, name, name === "Echo" ? "Absent" : "Evaluated");
  await expect(page.getByRole("combobox", { name: "Place 1" }).getByRole("option", { name: "Echo" })).toHaveCount(0);
  await rankAndSubmit(page);
  const complete = page.getByText("You completed the practice round.");
  await expect(complete).toBeVisible();
  await page.reload();
  await expect(complete).toBeVisible();
  await expect(organizer.getByText("Open · 1 submitted")).toBeVisible(sync);
  await organizer.getByRole("button", { name: "Close practice" }).click();
  await expect(organizer.getByText("Closed · 1 submitted")).toBeVisible();
  await startLive(organizer);
  await expect(page.getByRole("button", { name: "Get a batch" })).toBeVisible(sync);
  await organizer.getByRole("button", { name: "Batch log" }).click();
  await expect(organizer.getByText("No batches to show.")).toBeVisible();
});

test("live visits and notes survive reload and the organizer sees one submitted batch", async ({ page, organizer }) => {
  await openSignIn(page, organizer);
  await checkIn(organizer);
  await startLive(organizer);
  await page.getByRole("button", { name: "Open judge portal" }).click();
  await page.getByRole("button", { name: "Get a batch" }).click();
  await expect(page.getByRole("button", { name: /^Evaluated ·/ })).toHaveCount(5);
  await expect(page.getByRole("button", { name: "Submit batch" })).toBeDisabled();
  await page.getByRole("button", { name: "Absent · Atlas", exact: true }).click();
  await page.getByRole("button", { name: "Cancel confirmation · Atlas" }).click();
  await visit(page, "Atlas");
  const notes = page.getByLabel("Notes (optional)");
  await notes.fill("Live demo worked offline");
  await expect(page.getByText("Notes saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(notes).toHaveValue("Live demo worked offline");
  await expect(page.getByRole("button", { name: /^Evaluated ·/ })).toHaveCount(4);
  await organizer.getByRole("button", { name: "Judges", exact: true }).click();
  await expect(organizer.getByText("1 / 5 resolved")).toBeVisible(sync);
  for (const name of projects.slice(1)) await visit(page, name);
  await rankAndSubmit(page);
  await expect(page.getByText(/All teams in your building have been sufficiently judged/)).toBeVisible();
  await expect(organizer.getByText(/5 \/ 5 reviews done ·/)).toBeVisible(sync);
  await organizer.getByRole("button", { name: "Batch log" }).click();
  const log = organizer.getByRole("list", { name: "Batch log" });
  await expect(log.getByRole("listitem")).toHaveCount(1);
  await expect(log).toContainText("Alex Judge · Batch #1");
  await expect(log).toContainText("Submitted");
  await expect(log).toContainText("Live demo worked offline");
});

test("active polling recovers from an error, detects pause, closure and reopening", async ({ page, organizer }) => {
  await openSignIn(page, organizer);
  await checkIn(organizer);
  await startLive(organizer);
  await page.clock.install();
  await page.getByRole("button", { name: "Open judge portal" }).click();
  await page.getByRole("button", { name: "Get a batch" }).click();
  await expect(page.getByLabel("Notes (optional)")).toBeVisible();

  let polls = 0;
  await page.route("**/live/judge", async (route) => {
    polls++;
    if (polls === 1) return route.fulfill({ status: 503, json: { detail: "Temporary failure" } });
    const response = await route.fetch();
    const view = await response.json();
    await route.fulfill({ json: { ...view, paused: polls === 2, status: polls === 3 ? "closed" : "judging" } });
  });
  await page.clock.fastForward(20_000);
  expect(polls).toBe(0);
  await page.clock.fastForward(10_000);
  await expect(page.getByText("Temporary failure")).toBeVisible();
  await page.clock.fastForward(10_000);
  await expect(page.getByText(/paused by an organizer/)).toBeVisible();
  await page.clock.fastForward(20_000);
  expect(polls).toBe(2);
  await page.clock.fastForward(10_000);
  await expect(page.getByText(/closed general judging/)).toBeVisible();
  await page.clock.fastForward(30_000);
  await expect(page.getByLabel("Notes (optional)")).toBeVisible();
  expect(polls).toBe(4);
});

test("a stale autosave after abandonment recovers the draft before the next poll", async ({ page, organizer }) => {
  await openSignIn(page, organizer);
  await checkIn(organizer);
  await startLive(organizer);
  await page.getByRole("button", { name: "Open judge portal" }).click();
  await page.getByRole("button", { name: "Get a batch" }).click();
  const notes = page.getByLabel("Notes (optional)");
  await expect(notes).toBeVisible();
  await organizer.getByRole("button", { name: "Judges", exact: true }).click();
  const abandon = organizer.getByRole("button", { name: "Abandon batch for Alex Judge" });
  await expect(abandon).toBeVisible(sync);
  organizer.once("dialog", (dialog) => dialog.accept());
  const response = organizer.waitForResponse("**/abandon");
  await abandon.click();
  expect((await response).ok()).toBeTruthy();
  await notes.fill("Keep this draft");
  await expect(page.getByLabel("Unsaved notes")).toHaveValue("Keep this draft");
  await expect(page.getByText(/previous batch was abandoned/)).toBeVisible();
});
