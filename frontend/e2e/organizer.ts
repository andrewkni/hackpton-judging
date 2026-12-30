import { randomUUID } from "node:crypto";
import { expect, type Page } from "@playwright/test";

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
