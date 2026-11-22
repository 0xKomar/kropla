import { expect, type Page, test } from "@playwright/test";
import { openMap } from "./open-map";

async function analyse(page: Page) {
  await page.goto("/?mock=1&delay=0");
  await openMap(page);
  await page
    .getByRole("searchbox", { name: "Numer działki" })
    .fill("260305_5.0022.271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await page.getByRole("button", { name: "Więcej opcji" }).click();
  await page.locator('input[type="date"]').fill("2026-06-15");
  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();
  await expect(page.getByRole("main", { name: "Pulpit" })).toBeVisible();
}

test("desktop: Pulpit with the map in a card, actions page, weir papers and docked Pola", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await analyse(page);

  // the map sits inside the Pulpit card, not behind it
  const slot = await page.locator(".ws-map-slot").boundingBox();
  const map = await page.locator(".map-shell").boundingBox();
  expect(slot && map).toBeTruthy();
  expect(Math.abs((map?.x ?? 0) - (slot?.x ?? 0))).toBeLessThan(2);
  expect(Math.abs((map?.width ?? 0) - (slot?.width ?? 0))).toBeLessThan(2);
  await expect(
    page.getByRole("heading", { name: "Woda w glebie" }),
  ).toBeVisible();
  const checkMapControls = async () => {
    const shell = page.locator(".map-shell");
    await expect
      .poll(() =>
        shell.evaluate((el) => {
          const tools = el.querySelector(".map-tools")?.getBoundingClientRect();
          const footer = el
            .querySelector(".map-status")
            ?.getBoundingClientRect();
          if (!tools || !footer) return false;
          const gap = el.getBoundingClientRect().right - tools.right;
          return gap >= 0 && gap <= 24 && tools.bottom <= footer.top;
        }),
      )
      .toBe(true);
  };
  await checkMapControls();
  const funding = page.getByRole("region", { name: "Dofinansowania" });
  await funding.getByText(/Nabory w twojej okolicy/).click();
  await expect(
    funding.getByText(/dotacja do budowy studni/).first(),
  ).toBeVisible();
  // no big table on the Pulpit
  await expect(
    page.getByRole("heading", { name: "Zastawki na rowach" }),
  ).toHaveCount(0);

  const nav = page.getByRole("navigation", { name: "Widoki" });
  await funding
    .getByRole("button", { name: "Sprawdź dopłaty do działań" })
    .click();
  await expect(
    page.getByRole("main", { name: "Działania i wnioski" }),
  ).toBeVisible();
  const z2 = page.locator(".ws-weir", {
    has: page.getByRole("heading", { name: "Zastawka Z2" }),
  });
  await expect(z2.getByText("Zgoda sąsiada")).toBeVisible();
  const download = page.waitForEvent("download");
  await z2
    .getByRole("button", { name: "Powiadomienie do Wód Polskich" })
    .click();
  expect((await download).suggestedFilename()).toBe(
    "powiadomienie-wody-polskie-Z2.txt",
  );
  await z2.getByRole("button", { name: "Dodaj do planu" }).click();
  const plan = page.locator(".ws-plan");
  await expect(plan.getByText("Zgoda na piśmie: działka 273")).toBeVisible();
  await plan.getByRole("checkbox", { name: /Sprawdź, czy w rowie/ }).check();
  await expect(plan.getByText("1 z 4")).toBeVisible();

  // Pola docks on the right and the workspace makes room for her
  await page.getByRole("button", { name: "Pola", exact: true }).click();
  const pola = page.getByRole("dialog", { name: "Pola" });
  await expect(pola).toBeVisible();
  const dock = await pola.boundingBox();
  expect(Math.round((dock?.x ?? 0) + (dock?.width ?? 0))).toBe(1440);
  const ws = await page.locator(".ws").boundingBox();
  expect(Math.round((ws?.x ?? 0) + (ws?.width ?? 0))).toBeLessThanOrEqual(
    Math.round(dock?.x ?? 0) + 1,
  );

  // the Pulpit remembers the plan stage
  await nav.getByRole("button", { name: "Pulpit" }).click();
  await expect(
    page.getByRole("button", { name: "Mój plan · 1/4" }),
  ).toBeVisible();

  await checkMapControls();
  await nav.getByRole("button", { name: "Mapa" }).click();
  await expect(page.getByRole("application", { name: /^Mapa/ })).toBeVisible();
  await page
    .getByRole("navigation", { name: "Widoki" })
    .getByRole("button", { name: "Pulpit" })
    .click();
  await expect(page.getByRole("main", { name: "Pulpit" })).toBeVisible();
});

test("phone: the tab bar switches between real views", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await analyse(page);
  const tabs = page.getByRole("navigation", { name: "Widoki raportu" });
  await expect(tabs.getByRole("button", { name: "Pulpit" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await tabs.getByRole("button", { name: "Działania", exact: true }).click();
  await expect(
    page.getByRole("main", { name: "Działania i wnioski" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Zastawka Z2" }),
  ).toBeVisible();
  await tabs.getByRole("button", { name: "Mapa", exact: true }).click();
  await expect(page.getByRole("application", { name: /^Mapa/ })).toBeVisible();
  await expect(page.locator(".ws")).toHaveCount(0);
  await tabs.getByRole("button", { name: "Pola" }).click();
  await expect(page.getByRole("dialog", { name: "Pola" })).toBeVisible();
});

test("printing from the dashboard keeps the view and prints one parcel cover", async ({
  page,
}) => {
  await analyse(page);
  await page.evaluate(() => {
    window.print = () => window.dispatchEvent(new Event("beforeprint"));
  });
  await page.getByRole("button", { name: "Drukuj raport" }).click();
  await page.emulateMedia({ media: "print" });
  const paper = page.getByRole("article", { name: "Raport do wydruku" });
  await expect(
    paper.getByRole("heading", { name: "Działka 271/2 · Zakrzów" }),
  ).toBeVisible();
  const economics = paper.locator(".paper-economics");
  await expect(economics).toHaveCSS("break-inside", "avoid-page");
  await expect(
    economics.getByRole("row", { name: /Deszczownia/ }),
  ).toBeVisible();
  await expect(paper.locator(".print-map")).toHaveCount(1);
  await expect(page.locator(".ws")).toBeHidden();
  await page.emulateMedia({ media: "screen" });
  await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await expect(page.getByRole("main", { name: "Pulpit" })).toBeVisible();
});
