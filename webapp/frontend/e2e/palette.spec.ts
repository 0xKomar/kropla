import { expect, test } from "@playwright/test";

test("Atlas uses Grafit regardless of the browser theme", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");

  await expect(page.locator("html")).toHaveAttribute("data-palette", "grafit");
  await expect(page.locator(".search-field")).toHaveCSS(
    "background-color",
    "rgb(28, 28, 30)",
  );
  await expect(page.locator(".map-status")).toHaveCSS(
    "background-color",
    "rgba(20, 20, 22, 0.94)",
  );
  await expect(page.getByRole("application")).toHaveCSS(
    "height",
    `${page.viewportSize()?.height}px`,
  );
});

test("Jasna changes the whole Atlas, including the map outline and legend", async ({
  page,
}) => {
  await page.goto("/?paleta=jasna&mock=1&delay=0");

  await expect(page.locator("html")).toHaveAttribute("data-palette", "jasna");
  await expect(page.locator(".search-field")).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  );
  await expect(page.locator(".map-status")).toHaveCSS(
    "background-color",
    "rgba(255, 255, 255, 0.94)",
  );
  await page
    .getByRole("searchbox", { name: "Numer działki" })
    .fill("Zakrzów 271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await expect(
    page.locator(
      '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
    ),
  ).toHaveCSS("stroke", "rgb(228, 0, 43)");

  await page.goto("/?paleta=nieznana");
  await expect(page.locator("html")).toHaveAttribute("data-palette", "grafit");
  await expect(page.locator(".search-field")).toHaveCSS(
    "background-color",
    "rgb(28, 28, 30)",
  );
});
