import { expect, test as base, type Page } from "@playwright/test";
import { addJudge, createEvent, issueCode, mapVenue, registerTeam, saved, signIn } from "./organizer";

const sync = { timeout: 15000 };
const test = base.extend<{ other: Page }>({
  other: async ({ page, browser }, runTest) => {
    await signIn(page);
    const name = await createEvent(page);
    const other = await browser.newPage();
    try {
      await signIn(other);
      const event = other.getByRole("group", { name, exact: true });
      await event.getByRole("button", { name: "Open", exact: true }).click();
      await expect(other.getByLabel("Hackathon name")).toHaveValue(name);
      await runTest(other);
    } finally {
      await other.close();
    }
  },
});

test("two organizer sessions sync settings and preserve concurrent edits", async ({ page, other }) => {
  const otherName = other.getByLabel("Hackathon name");
  const name = await otherName.inputValue();
  const updated = name + " synced";
  await page.getByLabel("Hackathon name").fill(updated);
  await saved(page);
  await expect(otherName).toHaveValue(updated, sync);

  await Promise.all([
    page.getByLabel("Target reviews per team").fill("6"),
    other.getByLabel("Max batches per judge").fill("9"),
  ]);
  await Promise.all([saved(page), saved(other)]);
  for (const session of [page, other]) {
    await expect(session.getByLabel("Target reviews per team")).toHaveValue("6", sync);
    await expect(session.getByLabel("Max batches per judge")).toHaveValue("9", sync);
  }
  await page.reload();
  await expect(page.getByLabel("Target reviews per team")).toHaveValue("6");
  await expect(page.getByLabel("Max batches per judge")).toHaveValue("9");
});

test("the venue map updates in both directions without a reload", async ({ page, other }) => {
  await other
    .getByRole("navigation", { name: "Event setup steps" })
    .getByRole("link", { name: "Venues & tables" })
    .click();
  await expect(other.getByText(/Add your first building/)).toBeVisible();
  await mapVenue(page);
  await expect(other.getByText("Tables 1-3, 5", { exact: true })).toBeVisible(sync);
  await other.getByRole("button", { name: "Edit tables" }).click();
  await other.getByLabel("Tables for Hall").fill("1-6");
  await other.getByRole("button", { name: "Save tables" }).click();
  await expect(page.getByText("Tables 1-6", { exact: true })).toBeVisible(sync);
  await expect(page.getByLabel("6 tables mapped, 6 available")).toBeVisible();
});

test("judge check-in sync preserves an unsaved email and both edits persist", async ({ page, other }) => {
  await mapVenue(page);
  for (const session of [page, other]) await session.getByRole("link", { name: "Judges & check-in" }).click();
  await expect(other.getByText("No judges added yet.")).toBeVisible();
  const roster = await addJudge(page);
  await expect(roster.getByRole("checkbox", { name: "Checked in" })).toBeDisabled();
  await issueCode(page, roster);
  const remote = other.getByRole("region", { name: "Judge roster" });
  const email = remote.getByLabel("Email");
  await expect(email).toHaveValue("alex@example.com", sync);
  await email.fill("changed@example.com");
  await roster.getByRole("checkbox", { name: "Checked in" }).check();
  await expect(remote.getByRole("checkbox", { name: "Checked in" })).toBeChecked(sync);
  await expect(email).toHaveValue("changed@example.com");
  await email.blur();
  await expect(roster.getByLabel("Email")).toHaveValue("changed@example.com", sync);
  await page.reload();
  await expect(roster.getByRole("checkbox", { name: "Checked in" })).toBeChecked();
  await expect(roster.getByLabel("Email")).toHaveValue("changed@example.com");
});

test("a stale table edit is rejected after polling and discard restores the saved assignment", async ({
  page,
  other,
}) => {
  await mapVenue(page);
  for (const session of [page, other]) await session.getByRole("link", { name: "Teams & Devpost" }).click();
  await expect(other.getByRole("heading", { name: "Teams (0)" })).toBeVisible();
  await registerTeam(page, "Atlas", "1");
  const draft = other.getByLabel("Table for Atlas");
  await expect(draft).toHaveValue("1", sync);
  await draft.fill("3");
  await page.getByLabel("Table for Atlas").fill("2");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("button", { name: "Save changes" })).toBeHidden();
  await expect(page.getByLabel("Table for Atlas")).toHaveValue("2");
  // Seeing a new team proves the observer refreshed the roster after the first write.
  await registerTeam(page, "Beacon", "5");
  await expect(other.getByLabel("Table for Beacon")).toHaveValue("5", sync);
  await expect(draft).toHaveValue("3");
  await other.getByRole("button", { name: "Save changes" }).click();
  await expect(other.getByText("Assignments changed. Reload before editing.")).toBeVisible();
  await other.getByRole("button", { name: "Discard" }).click();
  await expect(draft).toHaveValue("2");
  await other.reload();
  await expect(draft).toHaveValue("2");
});

test("practice changes reach the live readiness panel without a manual refresh", async ({ page, other }) => {
  await other.getByRole("link", { name: "Live judging" }).click();
  const closed = other.getByText("Practice closed · 0 submitted");
  await expect(closed).toBeVisible();
  await page.getByRole("link", { name: "Practice round" }).click();
  await page.getByRole("button", { name: "Open practice" }).click();
  await expect(other.getByText("Practice open · 0 submitted")).toBeVisible(sync);
  await page.getByRole("button", { name: "Close practice" }).click();
  await expect(closed).toBeVisible(sync);
});
