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
});
