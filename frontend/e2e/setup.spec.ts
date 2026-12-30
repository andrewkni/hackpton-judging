import { expect, test, type Page } from "@playwright/test";
import { createEvent, signIn } from "./organizer";

async function addLocation(page: Page, kind: "building" | "room", name: string) {
  await page.getByRole("button", { name: "+ Add " + kind }).click();
  const dialog = page.getByRole("dialog", { name: "Add " + kind });
  await dialog.getByRole("textbox").fill(name);
  await dialog.getByRole("button", { name: "Add " + kind }).click();
  await expect(dialog).toBeHidden();
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
  await createEvent(page);
  await page
    .getByRole("navigation", { name: "Event setup steps" })
    .getByRole("link", { name: "Venues & tables" })
    .click();
  await addLocation(page, "building", "Campus");
  await addLocation(page, "room", "Hall");
  await page.getByLabel("Tables for Hall").fill("1-3, 5");
  await page.getByRole("button", { name: "Save tables" }).click();
  await expect(page.getByText("Tables 1-3, 5", { exact: true })).toBeVisible();
});

test("rooms reject overlapping tables and persist a move between rooms", async ({ page }) => {
  await addLocation(page, "room", "Annex");
  const input = page.getByLabel("Tables for Annex");
  const save = page.getByRole("button", { name: "Save tables" });
  await input.fill("4-2");
  await save.click();
  await expect(page.getByText(/ascending order/)).toBeVisible();
  await input.fill("3-4");
  await save.click();
  await expect(page.getByText("Table 3 is mapped to another room.")).toBeVisible();
  await input.fill("4");
  await save.click();
  await expect(page.getByText("Tables 4", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Move tables" }).click();
  const dialog = page.getByRole("dialog", { name: "Move tables" });
  await dialog.getByLabel("From").selectOption({ label: "Campus · Hall" });
  await dialog.getByLabel("Table numbers").fill("5");
  await dialog.getByRole("combobox", { name: "To", exact: true }).selectOption({ label: "Campus · Annex" });
  await dialog.getByRole("button", { name: "Confirm move" }).click();
  await expect(page.getByText("Tables 4-5", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Tables 1-3", { exact: true })).toBeVisible();
  await expect(page.getByText("Tables 4-5", { exact: true })).toBeVisible();
  await expect(page.getByLabel("5 tables mapped, 5 available")).toBeVisible();
});

test("judge check-in, building, and personal code persist across reloads", async ({ page }) => {
  await page.getByRole("link", { name: "Judges & check-in" }).click();
  await page.getByRole("button", { name: "+ Add judge" }).click();
  const roster = page.getByRole("region", { name: "Judge roster" });
  await roster.getByLabel("Name", { exact: true }).fill("Alex Judge");
  await roster.getByLabel("Email").fill("alex@example.com");
  await roster.getByLabel("Building").selectOption({ label: "Campus" });
  await roster.getByRole("button", { name: "Add judge", exact: true }).click();
  await expect(page.getByText("0 of 1 checked in")).toBeVisible();
  const checkIn = roster.getByRole("checkbox", { name: "Checked in" });
  await checkIn.check();
  await expect(page.getByText("1 of 1 checked in")).toBeVisible();
  await roster.getByRole("button", { name: "Issue code for Alex Judge" }).click();
  await page.getByRole("button", { name: "Issue personal code" }).click();
  const code = roster.getByLabel("Personal code");
  await expect(code).toHaveText(/^[A-Z0-9]{4}(-[A-Z0-9]{4}){2}$/);
  const issued = await code.innerText();
  await page.reload();
  await expect(checkIn).toBeChecked();
  await expect(roster.getByLabel("Email")).toHaveValue("alex@example.com");
  await expect(roster.locator("option:checked")).toHaveText("Campus");
  await expect(code).toHaveText(issued);
  const checkout = page.waitForResponse(
    (response) => response.request().method() === "PATCH" && response.url().includes("/judges/"),
  );
  await checkIn.uncheck();
  expect((await checkout).ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByText("0 of 1 checked in")).toBeVisible();
  await expect(checkIn).not.toBeChecked();
});

test("Devpost preview protects the roster, merges sponsor rows and supports table overrides", async ({ page }) => {
  await page.getByRole("link", { name: "Teams & Devpost" }).click();
  await page.getByRole("button", { name: "+ Register team" }).click();
  const registration = page.getByRole("dialog", { name: "Register team" });
  await registration.getByLabel("Project name").fill("Original team");
  await registration.getByLabel("Table number").selectOption("1");
  await registration.getByRole("button", { name: "Register team" }).click();
  const original = page.getByLabel("Table for Original team");
  await expect(original).toHaveValue("1");

  const dialog = page.getByRole("dialog", { name: "Import Devpost CSV" });
  const openImport = page.getByRole("button", { name: "Import Devpost CSV" });
  const upload = dialog.getByLabel(/Devpost project opt-in export/);
  await openImport.click();
  await upload.setInputFiles({
    name: "missing-columns.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("Project Title\nIncomplete project\n"),
  });
  await expect(dialog.getByRole("alert")).toContainText("Map the project title");
  await expect(dialog.getByRole("button", { name: "Replace roster and import" })).toHaveCount(0);

  async function preview() {
    await upload.setInputFiles("../docs/examples/devpost.csv");
    await expect(dialog.getByRole("alert")).toContainText("replace the current roster");
    await expect(dialog.getByText("2 projects", { exact: true })).toBeVisible();
    await expect(dialog.getByText("1 non-submitted rows skipped")).toBeVisible();
  }
  await preview();
  await dialog.getByRole("button", { name: "Close" }).click();
  await page.reload();
  await expect(original).toHaveValue("1");
  await openImport.click();
  await preview();
  await dialog.getByRole("button", { name: "Replace roster and import" }).click();
  const tree = page.getByLabel("Table for Tree Atlas");
  const study = page.getByLabel("Table for Study Buddy");
  await expect(tree).toHaveValue("");
  await expect(study).toHaveValue("");
  await expect(original).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Teams (2)" })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: "Tree Atlas" });
  await row.getByText("2 sponsor entries").click();
  await expect(row.getByText("Best Maps")).toBeVisible();
  await expect(row.getByText("Best Data")).toBeVisible();

  await page.getByRole("button", { name: "Assign table numbers" }).click();
  await page.getByLabel("Override for Tree Atlas").fill("5");
  await page.getByRole("button", { name: "Preview assignments" }).click();
  await expect(row).toContainText("Override");
  await page.getByRole("button", { name: "Save assignments" }).click();
  await expect(tree).toHaveValue("5");
  await page.reload();
  await expect(tree).toHaveValue("5");
  await expect(study).toHaveValue(/^[123]$/);
  const available = (await study.inputValue()) === "2" ? "3" : "2";
  await study.fill("5");
  await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();
  await expect(row.getByText("Duplicate table")).toBeVisible();
  await study.fill(available);
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("button", { name: "Save changes" })).toBeHidden();
  await expect(study).toHaveValue(available);
  await page.reload();
  await expect(study).toHaveValue(available);
});
