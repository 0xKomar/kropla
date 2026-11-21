import { expect, test } from "@playwright/test";

test("strona startowa pokazuje mapę i pole wyszukiwania", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle("Woda na działce");
  await expect(
    page.getByPlaceholder("Wpisz numer działki lub kliknij ją na mapie"),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Woda na działce" }),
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
    page.getByRole("heading", { name: "Działka 271/2 · Zakrzów" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toBeVisible();
  await expect(page.locator(".leaflet-marker-icon")).toHaveCount(6);
});

test("raport demonstracyjny jest dostępny przez serwer frontendu", async ({
  request,
}) => {
  const response = await request.get("/api/demo/report");

  expect(response.ok()).toBe(true);
  expect(await response.json()).toMatchObject({ mode: "demo" });
});
