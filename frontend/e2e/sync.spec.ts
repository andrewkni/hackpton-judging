import { expect, test } from "@playwright/test";
import { createEvent, saved, signIn } from "./organizer";

test("two organizer sessions sync settings and preserve concurrent edits", async ({ page, browser }) => {
  await signIn(page);
  const name = await createEvent(page);
  const other = await browser.newPage();
  try {
    await signIn(other);
    await other.getByLabel("Current event").selectOption({ label: name });
    const otherName = other.getByLabel("Hackathon name");
    await expect(otherName).toHaveValue(name);
    const updated = name + " synced";
    await page.getByLabel("Hackathon name").fill(updated);
    await saved(page);
    await expect(otherName).toHaveValue(updated, { timeout: 15000 });

    await Promise.all([
      page.getByLabel("Target reviews per team").fill("6"),
      other.getByLabel("Max batches per judge").fill("9"),
    ]);
    await Promise.all([saved(page), saved(other)]);
    for (const session of [page, other]) {
      await expect(session.getByLabel("Target reviews per team")).toHaveValue("6", { timeout: 15000 });
      await expect(session.getByLabel("Max batches per judge")).toHaveValue("9", { timeout: 15000 });
    }
    await page.reload();
    await expect(page.getByLabel("Target reviews per team")).toHaveValue("6");
    await expect(page.getByLabel("Max batches per judge")).toHaveValue("9");
  } finally {
    await other.close();
  }
});
