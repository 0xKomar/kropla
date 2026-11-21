import { expect, test } from "@playwright/test";

test("strona wyświetla status działającego API", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "KOWR" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("API działa");
});

test("raport demonstracyjny jest dostępny przez serwer frontendu", async ({
  request,
}) => {
  const response = await request.get("/api/demo/report");

  expect(response.ok()).toBe(true);
  expect(await response.json()).toMatchObject({ mode: "demo" });
});
