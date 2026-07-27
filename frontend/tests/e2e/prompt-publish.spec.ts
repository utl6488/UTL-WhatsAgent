import { test, expect } from "@playwright/test";

test.describe("Prompt publish flow", () => {
  test("navigates to prompts page", async ({ page }) => {
    await page.goto("/prompts");
    await expect(page.getByRole("heading", { name: /prompts/i })).toBeVisible();
  });

  test("opens a prompt for editing", async ({ page }) => {
    await page.goto("/prompts");
    const firstPrompt = page.getByRole("listitem").first().or(page.getByRole("row").nth(1));
    await firstPrompt.click();
    // Should show the prompt editor
    await expect(page.getByText(/editor|version/i)).toBeVisible();
  });

  test("opens publish dialog and confirms", async ({ page }) => {
    await page.goto("/prompts");
    const firstPrompt = page.getByRole("listitem").first().or(page.getByRole("row").nth(1));
    await firstPrompt.click();
    await page.getByRole("button", { name: /publish/i }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByText(/publish|confirm|impact/i)).toBeVisible();
  });
});
