import { expect, test, type Locator, type Page } from "@playwright/test";
import { createEvent, mapVenue, registerTeam, signIn } from "./organizer";

test.use({ viewport: { width: 393, height: 852 }, reducedMotion: "reduce" });

async function checkWidths(page: Page, check: () => Promise<void>) {
  await page.evaluate(() => document.fonts.ready);
  for (const width of [320, 430, 393]) {
    await test.step(width + "px", async () => {
      await page.setViewportSize({ width, height: 852 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await check();
    });
  }
}

async function bounds(item: Locator) {
  await expect(item).toBeVisible();
  return item.evaluate((element) => {
    const { left, right, top, bottom } = element.getBoundingClientRect();
    return { left, right, top, bottom };
  });
}

async function checkEventId(page: Page, title: Locator, panel: Locator, code: string, screenshot: string) {
  const id = panel.getByText("Event ID " + code, { exact: true });
  await checkWidths(page, async () => {
    const heading = await bounds(title);
    const label = await bounds(id);
    const value = await bounds(id.locator("strong"));
    expect(label.left).toBeCloseTo(heading.left, 0);
    expect(label.top).toBeGreaterThanOrEqual(heading.bottom);
    expect(value.right).toBeLessThanOrEqual((await bounds(panel)).right);
    expect(await id.locator("strong").evaluate((el) => el.getClientRects().length)).toBe(1);
  });
  if (test.info().project.name === "chromium") {
    await expect(panel).toHaveScreenshot(screenshot, { mask: [id.locator("strong")], maxDiffPixelRatio: 0.02 });
  }
}

test("event IDs align with the event name and judge heading on phones", async ({ page }) => {
  await signIn(page);
  const name = await createEvent(page, "HackPrinceton F26");
  const code = await page
    .getByText(/^Event ID /)
    .locator("strong")
    .innerText();
  await page.getByRole("link", { name: "My Events" }).click();
  const card = page.getByText(code, { exact: true }).locator("../../..");
  const title = card.getByRole("heading", { name, exact: true });
  await checkEventId(page, title, card, code, "event-card.png");
  await card.getByRole("button", { name: "Open", exact: true }).click();
  await page.getByRole("link", { name: "Judges & check-in" }).click();
  const judges = page.getByRole("heading", { name: "Judges & check-in" });
  await expect(page.getByText("0 of 0 checked in")).toBeVisible();
  await checkEventId(page, judges, judges.locator(".."), code, "judge-header.png");
});

test("mobile finalist cards keep project names and all three metrics readable", async ({ page }) => {
  await signIn(page);
  await createEvent(page);
  await mapVenue(page);
  await page.getByRole("link", { name: "Teams & Devpost" }).click();
  const project = "HackPrincetonCommunityProjectWithALongName";
  await registerTeam(page, project, "1");
  await page.getByRole("link", { name: "Finalist selection" }).click();
  const table = page.getByRole("table", { name: /finalist standings/ });
  const row = table.locator("tbody tr").filter({ hasText: project });
  await expect(row.getByText("Incomplete")).toBeVisible();
  const cells = row.locator("td");
  await checkWidths(page, async () => {
    await expect(table.locator("thead")).toBeHidden();
    const heading = await bounds(cells.first());
    const card = await bounds(row);
    let previousRight = card.left;
    for (const [index, label] of ["Table", "Reviews", "Avg. points"].entries()) {
      const cell = cells.nth(index + 1);
      await expect(cell.getByText(label, { exact: true })).toBeVisible();
      const metric = await bounds(cell);
      expect(metric.top).toBeGreaterThanOrEqual(heading.bottom);
      expect(metric.left).toBeGreaterThanOrEqual(previousRight);
      expect(metric.right).toBeLessThanOrEqual(card.right);
      previousRight = metric.right;
    }
    expect(await cells.evaluateAll((items) => items.every((el) => el.scrollWidth <= el.clientWidth))).toBe(true);
  });
  if (test.info().project.name === "chromium") {
    await expect(row).toHaveScreenshot("finalist-card.png", { maxDiffPixelRatio: 0.02 });
  }
});
