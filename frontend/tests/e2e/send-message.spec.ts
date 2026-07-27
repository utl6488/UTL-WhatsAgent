import { test, expect } from "@playwright/test";

test.describe("Send message flow", () => {
  test("navigates to conversations page", async ({ page }) => {
    await page.goto("/conversations");
    await expect(page.getByRole("heading", { name: /conversations/i })).toBeVisible();
  });

  test("opens a conversation and shows message list", async ({ page }) => {
    await page.goto("/conversations");
    // Click first conversation in the list
    const firstConvo = page.getByRole("listitem").first();
    await firstConvo.click();
    await expect(page.getByRole("textbox", { name: /message/i })).toBeVisible();
  });

  test("types and sends a message", async ({ page }) => {
    await page.goto("/conversations");
    const firstConvo = page.getByRole("listitem").first();
    await firstConvo.click();
    const composer = page.getByRole("textbox", { name: /message/i });
    await composer.fill("Hello from e2e test");
    await page.getByRole("button", { name: /send/i }).click();
    await expect(page.getByText("Hello from e2e test")).toBeVisible();
  });
});
