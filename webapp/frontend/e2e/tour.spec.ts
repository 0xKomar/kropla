import { expect, type Page, test } from "@playwright/test";

const tourCard = (page: Page) => page.locator(".tour-card");

async function expectStep(page: Page, title: string, counter: string) {
  const card = page.getByRole("dialog", { name: title });
  await expect(card).toBeVisible();
  await expect(card).toHaveAttribute("data-ready", "true");
  await expect(card.locator(".tour-guide")).toContainText(counter);
  await expect(
    card.getByRole("button", { name: /Dalej|Zakończ/ }),
  ).toBeFocused();
}

test("automated browsers never get the tour offer", async ({ page }) => {
  await page.goto("/?mock=1&delay=0");
  await expect(
    page.getByRole("button", { name: "Szukaj działki" }),
  ).toBeVisible();
  await expect(page.getByText("Pierwszy raz?")).toHaveCount(0);
  await expect(tourCard(page)).toHaveCount(0);
});

test("first visit shows the offer, remembered after the choice", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "webdriver", { get: () => false });
  });
  await page.goto("/?mock=1&delay=0");
  const offer = page.getByRole("region", { name: "Pierwszy raz?" });
  await expect(offer).toContainText("Pola pokaże Ci, jak to działa (1 min)");
  await offer.getByRole("button", { name: "Nie teraz" }).click();
  await expect(offer).toHaveCount(0);

  await page.reload();
  await expect(
    page.getByRole("button", { name: "Szukaj działki" }),
  ).toBeVisible();
  await expect(page.getByText("Pierwszy raz?")).toHaveCount(0);

  await page
    .getByRole("button", { name: "Jak to działa?", exact: true })
    .click();
  await expectStep(page, "Znajdź swoją działkę", "1/12");
});

test("the offer does not break the app when storage throws", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "webdriver", { get: () => false });
    Object.defineProperty(window, "localStorage", {
      get: () => {
        throw new DOMException("blocked", "SecurityError");
      },
    });
  });
  await page.goto("/?mock=1&delay=0");
  const offer = page.getByRole("region", { name: "Pierwszy raz?" });
  await offer.getByRole("button", { name: "Pokaż" }).click();
  await expectStep(page, "Znajdź swoją działkę", "1/12");
  await page.keyboard.press("Escape");
  await expect(tourCard(page)).toHaveCount(0);
});

test("?tour=1 walks the whole tour on the example parcel", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/?mock=1&delay=0&tour=1");
  const next = () =>
    tourCard(page).getByRole("button", { name: "Dalej" }).click();

  await expectStep(page, "Znajdź swoją działkę", "1/12");
  await expect(page.locator(".tour-spotlight")).toBeVisible();
  await next();

  await expectStep(page, "Działka na mapie", "2/12");
  await expect(
    tourCard(page).getByRole("button", { name: "Wstecz" }),
  ).toBeEnabled();
  await tourCard(page)
    .getByRole("button", { name: "Pokaż na przykładowej działce" })
    .click();
  await expect(tourCard(page)).toContainText("Wybraną działkę obrysowuję");
  await next();

  await expectStep(page, "Uprawa i data", "3/12");
  await expect(
    page.getByRole("heading", { name: "Działka 271/2" }),
  ).toBeVisible();
  await next();

  await expectStep(page, "Sprawdź wodę", "4/12");
  await tourCard(page).getByRole("button", { name: "Uruchom analizę" }).click();

  // the finished report opens the farmer's workspace
  await expectStep(page, "Twój pulpit", "5/12");
  await expect(page.getByRole("main", { name: "Pulpit" })).toBeVisible();
  await next();
  await expectStep(page, "Działania i wnioski", "6/12");
  await expect(
    page.getByRole("main", { name: "Działania i wnioski" }),
  ).toBeVisible();
  await next();

  await expectStep(page, "Najważniejsze na początek", "7/12");
  await expect(
    page.getByRole("heading", { name: "Działka 271/2", exact: true }),
  ).toBeVisible();
  await page.keyboard.press("ArrowRight");

  await expectStep(page, "Co warto zrobić", "8/12");
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#actions .funding").first()).toBeVisible();
  await page.keyboard.press("ArrowRight");

  await expectStep(page, "Nabory w twojej okolicy", "9/12");
  await page.keyboard.press("ArrowLeft");
  await expectStep(page, "Co warto zrobić", "8/12");
  await page.keyboard.press("ArrowRight");
  await expectStep(page, "Nabory w twojej okolicy", "9/12");
  await next();

  await expectStep(page, "Warstwy i znaczniki", "10/12");
  await next();
  await expectStep(page, "Zapytaj mnie", "11/12");
  await next();
  await expectStep(page, "Wydruk i PDF", "12/12");
  await tourCard(page).getByRole("button", { name: "Zakończ" }).click();

  await expect(tourCard(page)).toHaveCount(0);
  expect(
    await page.evaluate(() => localStorage.getItem("kowr-tour-seen")),
  ).toBe("1");
  // The demo report stays on screen for the farmer.
  await expect(
    page.getByRole("heading", { name: "Działka 271/2", exact: true }),
  ).toBeVisible();
});

test("on a phone the tour starts in the Pola chat and keeps the target uncovered", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?mock=1&delay=0&tour=1");

  await expectStep(page, "Cześć, jestem Pola", "1/13");
  await expect(
    page.getByRole("button", { name: "Mapa", exact: true }),
  ).toBeVisible();
  await tourCard(page).getByRole("button", { name: "Dalej" }).click();

  await expectStep(page, "Znajdź swoją działkę", "2/13");
  await expect(page.locator(".pola-widget")).toHaveCount(0);
  await expect(tourCard(page)).toHaveAttribute("data-dock", "bottom");

  const spotlight = await page.locator(".tour-spotlight").boundingBox();
  const card = await tourCard(page).boundingBox();
  expect(spotlight && card).toBeTruthy();
  if (spotlight && card)
    expect(spotlight.y + spotlight.height).toBeLessThanOrEqual(card.y);

  await page.keyboard.press("Escape");
  await expect(tourCard(page)).toHaveCount(0);
});
