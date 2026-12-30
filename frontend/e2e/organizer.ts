import { randomUUID } from "node:crypto";
import { expect, type Locator, type Page } from "@playwright/test";

export async function signIn(page: Page, password = process.env.E2E_PASSWORD!) {
  await page.goto("/");
  await page.getByRole("link", { name: "Organizer sign-in" }).click();
  await page.getByLabel("Username or email").fill("owner@example.com");
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

export async function createEvent(page: Page) {
  const name = "E2E " + randomUUID();
  await page.getByRole("link", { name: "My Events" }).click();
  await page.getByRole("button", { name: "+ New event" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Event name").fill(name);
  await dialog.getByRole("button", { name: "Create event" }).click();
  await expect(page.getByLabel("Hackathon name")).toHaveValue(name);
  return name;
}

export function saved(page: Page) {
  return expect(page.getByRole("status").filter({ hasText: /^Saved$/ })).toBeVisible();
}

export async function addLocation(page: Page, kind: "building" | "room", name: string) {
  await page.getByRole("button", { name: "+ Add " + kind }).click();
  const dialog = page.getByRole("dialog", { name: "Add " + kind });
  await dialog.getByRole("textbox").fill(name);
  await dialog.getByRole("button", { name: "Add " + kind }).click();
  await expect(dialog).toBeHidden();
}

export async function mapVenue(page: Page, tables = "1-3, 5") {
  await page
    .getByRole("navigation", { name: "Event setup steps" })
    .getByRole("link", { name: "Venues & tables" })
    .click();
  await addLocation(page, "building", "Campus");
  await addLocation(page, "room", "Hall");
  await page.getByLabel("Tables for Hall").fill(tables);
  await page.getByRole("button", { name: "Save tables" }).click();
  await expect(page.getByText("Tables " + tables, { exact: true })).toBeVisible();
}

export async function addJudge(page: Page) {
  await page.getByRole("button", { name: "+ Add judge" }).click();
  const roster = page.getByRole("region", { name: "Judge roster" });
  await roster.getByLabel("Name", { exact: true }).fill("Alex Judge");
  await roster.getByLabel("Email").fill("alex@example.com");
  await roster.getByLabel("Building").selectOption({ label: "Campus" });
  await roster.getByRole("button", { name: "Add judge", exact: true }).click();
  await expect(page.getByText("0 of 1 checked in")).toBeVisible();
  return roster;
}

export async function issueCode(page: Page, roster: Locator) {
  await roster.getByRole("button", { name: "Issue code for Alex Judge" }).click();
  await page.getByRole("button", { name: "Issue personal code" }).click();
  const code = roster.getByLabel("Personal code");
  await expect(code).toHaveText(/^[A-Z0-9]{4}(-[A-Z0-9]{4}){2}$/);
  return code.innerText();
}

export async function registerTeam(page: Page, name: string, table: string) {
  await page.getByRole("button", { name: "+ Register team" }).click();
  const registration = page.getByRole("dialog", { name: "Register team" });
  await registration.getByLabel("Project name").fill(name);
  await registration.getByLabel("Table number").selectOption(table);
  await registration.getByRole("button", { name: "Register team" }).click();
  await expect(page.getByLabel("Table for " + name)).toHaveValue(table);
}
