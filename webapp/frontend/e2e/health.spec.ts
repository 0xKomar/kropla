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

test("raport częściowy udostępnia stany danych przez serwer frontendu", async ({
  request,
}) => {
  const response = await request.get("/api/demo/partial-report");

  expect(response.ok()).toBe(true);
  expect(await response.json()).toMatchObject({
    mode: "demo",
    evidence: {
      terrain: { status: "available", evidence_type: "modeled" },
      water_deficit: {
        status: "unavailable",
        reason: expect.stringContaining("Brakuje danych o uprawie"),
      },
      recommendations: { status: "not_generated" },
    },
  });
});
