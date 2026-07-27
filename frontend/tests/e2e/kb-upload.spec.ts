import { test, expect } from "@playwright/test";

test.describe("Knowledge base upload flow", () => {
  test("navigates to knowledge base page", async ({ page }) => {
    await page.goto("/knowledge-base");
    await expect(page.getByRole("heading", { name: /knowledge base/i })).toBeVisible();
  });

  test("shows upload dropzone", async ({ page }) => {
    await page.goto("/knowledge-base");
    await expect(page.getByText(/drag.*drop|upload/i)).toBeVisible();
  });

  test("uploads a file via dropzone", async ({ page }) => {
    await page.goto("/knowledge-base");
    // Create a test file and upload via the file input
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: "test-doc.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("fake pdf content"),
    });
    // Expect progress or success indicator
    await expect(page.getByText(/uploading|uploaded|processing/i)).toBeVisible();
  });
});
