import { expect, test } from "@playwright/test";
import { openWorkspaceView } from "./open-map";

test("strona startowa pokazuje mapę i pole wyszukiwania", async ({ page }) => {
  const statusPromise = page.waitForResponse((response) =>
    response.url().endsWith("/api/health"),
  );
  await page.goto("/");

  const health = await statusPromise;
  expect(health.ok()).toBe(true);
  expect(await health.json()).toEqual({ status: "ok" });
  await expect(page).toHaveTitle("Woda na polu");
  await expect(
    page.getByPlaceholder("Wpisz numer działki lub kliknij ją na mapie"),
  ).toBeVisible();
  await expect(
    page.getByRole("application", { name: /^Mapa\./ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Warstwy mapy" }),
  ).toBeVisible();
  await expect(page.getByText("Serwer chwilowo nie odpowiada")).toHaveCount(0);
});

test("tryb pokazowy prowadzi od wyszukania działki do raportu", async ({
  page,
}) => {
  await page.goto("/?mock=1&delay=300");

  await page
    .getByPlaceholder("Wpisz numer działki lub kliknij ją na mapie")
    .fill("Zakrzów 271/2");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Działka 271/2" }),
  ).toBeVisible();

  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Działka 271/2" }),
  ).toBeVisible();
  await openWorkspaceView(page, "actions");
  await expect(
    page.getByRole("heading", { name: "Działka 271/2", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toBeVisible();
  await expect(page.locator(".leaflet-marker-icon")).toHaveCount(7);

  const local = page.getByRole("region", { name: /Nabory w twojej okolicy/ });
  // Open and announced calls first; past and undated ones behind a toggle.
  await expect(local.getByRole("listitem")).toHaveCount(2);
  await expect(local.locator(".local-chip").first()).toHaveText(
    /^Otwarty do 11\.12\.2026/,
  );
  await local
    .getByRole("button", { name: "Pokaż zakończone i bez terminu (2)" })
    .click();
  await expect(local.getByRole("listitem")).toHaveCount(4);
  await expect(local.getByText(/to nie jest obietnica dotacji/)).toBeVisible();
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
