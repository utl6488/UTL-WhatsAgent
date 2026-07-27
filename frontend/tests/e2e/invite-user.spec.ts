import { test, expect } from "@playwright/test";

test.describe("Invite user flow", () => {
  test("navigates to users page", async ({ page }) => {
    await page.goto("/users");
    await expect(page.getByRole("heading", { name: /users/i })).toBeVisible();
  });

  test("opens invite dialog", async ({ page }) => {
    await page.goto("/users");
    await page.getByRole("button", { name: /invite/i }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByLabel(/email/i)).toBeVisible();
  });

  test("submits invite form with valid email", async ({ page }) => {
    await page.goto("/users");
    await page.getByRole("button", { name: /invite/i }).click();
    await page.getByLabel(/email/i).fill("newuser@example.com");
    await page.getByRole("button", { name: /send invite/i }).click();
    // Expect success feedback
    await expect(page.getByText(/invitation sent|invited/i)).toBeVisible();
  });
});
