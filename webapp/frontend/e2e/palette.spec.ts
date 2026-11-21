import { expect, test } from "@playwright/test";

test("starter używa palety grafit jako domyślnej", async ({ page }) => {
  await page.goto("/");

  await expect(page.locator("html")).toHaveAttribute("data-palette", "grafit");
  await expect(page.getByRole("status")).toHaveCSS(
    "background-color",
    "rgba(20, 20, 22, 0.94)",
  );
});

test("jasna zmienia kolory globalnie, a nieznana paleta wraca do grafitu", async ({
  page,
}) => {
  await page.goto("/?paleta=jasna");

  await expect(page.locator("html")).toHaveAttribute("data-palette", "jasna");
  await expect(page.locator("html")).toHaveCSS(
    "background-color",
    "rgb(238, 240, 242)",
  );
  await expect(page.getByRole("status")).toHaveCSS(
    "background-color",
    "rgba(255, 255, 255, 0.94)",
  );

  await page.goto("/?paleta=nieznana");

  await expect(page.locator("html")).toHaveAttribute("data-palette", "grafit");
  await expect(page.locator("html")).toHaveCSS(
    "background-color",
    "rgb(220, 220, 222)",
  );
});
