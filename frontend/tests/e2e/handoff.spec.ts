import { test, expect } from "@playwright/test";

test.describe("Agent handoff flow", () => {
  test("navigates to an active conversation", async ({ page }) => {
    await page.goto("/conversations");
    const firstConvo = page.getByRole("listitem").first();
    await firstConvo.click();
    await expect(page.getByRole("textbox", { name: /message/i })).toBeVisible();
  });

  test("clicks handoff button and confirms", async ({ page }) => {
    await page.goto("/conversations");
    const firstConvo = page.getByRole("listitem").first();
    await firstConvo.click();
    await page.getByRole("button", { name: /take over|handoff/i }).click();
    // Confirm the handoff action
    await expect(page.getByText(/handoff|you are now handling/i)).toBeVisible();
  });

  test("shows handoff banner after takeover", async ({ page }) => {
    await page.goto("/conversations");
    const firstConvo = page.getByRole("listitem").first();
    await firstConvo.click();
    await page.getByRole("button", { name: /take over|handoff/i }).click();
    await expect(page.getByRole("banner").or(page.getByText(/ai paused|agent mode/i))).toBeVisible();
  });
});
