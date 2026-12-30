import { expect, test } from "@playwright/test";
import { createEvent, saved, signIn } from "./organizer";

test("protected routes require login, sessions survive reload and sign-out revokes access", async ({ page }) => {
  await page.goto("/admin/events");
  const login = page.getByRole("heading", { name: "Organizer sign-in" });
  await expect(login).toBeVisible();
  await signIn(page);
  const events = page.getByRole("link", { name: "My Events" });
  await expect(events).toBeVisible();
  await page.reload();
  await expect(events).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/");
  await page.goto("/admin/setup");
  await expect(login).toBeVisible();
});

test("wrong password shows an error", async ({ page }) => {
  await signIn(page, "incorrect password");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("password is incorrect");
  await expect(page.getByLabel("Username or email")).toBeVisible();
});

test("new event defaults, settings autosave, reload and event switching", async ({ page }) => {
  await signIn(page);
  const original = await createEvent(page);
  const code = page.getByText(/^Event ID [A-F0-9]{10}$/);
  await expect(code).toBeVisible();
  const firstCode = await code.innerText();
  const name = page.getByLabel("Hackathon name");
  const batches = page.getByLabel("Max batches per judge");
  const target = page.getByLabel("Target reviews per team");
  const main = page.getByLabel("Main tracks");
  const sponsor = page.getByLabel("Sponsor tracks");
  await expect(batches).toHaveValue("5");
  await expect(target).toHaveValue("4");
  const renamed = original + " updated";
  await name.fill(renamed);
  await main.fill("Health\nEducation");
  await sponsor.fill("Cloud\nHardware");
  await batches.fill("8");
  await target.fill("3");
  await saved(page);
  await page.reload();
  await expect(name).toHaveValue(renamed);
  await expect(main).toHaveValue("Health\nEducation");
  await expect(sponsor).toHaveValue("Cloud\nHardware");
  await expect(batches).toHaveValue("8");
  await expect(target).toHaveValue("3");
  await createEvent(page);
  await expect(target).toHaveValue("4");
  await page.getByLabel("Current event").selectOption({ label: renamed });
  await expect(name).toHaveValue(renamed);
  await expect(code).toHaveText(firstCode);
  await expect(target).toHaveValue("3");
});

test("invalid limits cannot overwrite saved settings", async ({ page }) => {
  await signIn(page);
  await createEvent(page);
  const target = page.getByLabel("Target reviews per team");
  await target.fill("2");
  await saved(page);
  await target.fill("0");
  await expect(page.getByText("Enter positive whole numbers for both limits.")).toBeVisible();
  // Let a polling cycle pass so a delayed autosave or refresh cannot hide a bad write.
  await page.waitForResponse((response) => new URL(response.url()).pathname === "/api/events" && response.ok());
  await expect(target).toHaveValue("0");
  await page.reload();
  await expect(target).toHaveValue("2");
});
