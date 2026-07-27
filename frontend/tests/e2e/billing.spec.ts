import { test, expect } from "@playwright/test";

test.describe("Billing page", () => {
  test("navigates to billing page", async ({ page }) => {
    await page.goto("/billing");
    await expect(page.getByRole("heading", { name: /billing/i })).toBeVisible();
  });

  test("shows current plan card", async ({ page }) => {
    await page.goto("/billing");
    await expect(page.getByText(/plan|subscription/i)).toBeVisible();
  });

  test("shows invoices section", async ({ page }) => {
    await page.goto("/billing");
    await expect(page.getByText(/invoices|payment history/i)).toBeVisible();
  });
});
