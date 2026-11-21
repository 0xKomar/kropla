import { expect, test } from "@playwright/test";

for (const viewport of [
  { width: 1500, height: 810 },
  { width: 320, height: 640 },
]) {
  test(`one Atlas panel at a time and draft preserved at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/?mock=1&delay=0");

    await page
      .getByRole("searchbox", { name: "Numer działki" })
      .fill("260305_5.0022.271/2");
    await page.getByRole("button", { name: "Szukaj działki" }).click();

    const parcel = page.getByRole("complementary", { name: "Panel działki" });
    const layersButton = page.getByRole("button", { name: "Warstwy mapy" });
    const legend = page.getByRole("dialog", { name: "Warstwy i legenda" });
    const date = page.locator('input[type="date"]');
    const boundary = page.locator(
      '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
    );
    const credit = page.locator(".map-attribution");

    await parcel.getByRole("combobox").selectOption("maize");
    await parcel.getByRole("button", { name: "Więcej opcji" }).click();
    await date.fill("2025-07-12");
    await layersButton.click();

    await expect(legend).toBeFocused();
    const cadastre = legend.getByRole("switch", { name: "Granice działek" });
    await expect(cadastre).toBeChecked();
    await expect(parcel).toHaveCount(0);
    await expect(page.locator(".sheet")).toHaveCount(1);
    await expect(date).toBeHidden();
    await expect(boundary).toBeVisible();
    await expect(credit).toContainText(/GUGiK|OpenStreetMap/);
    const legendBounds = await legend.boundingBox();
    const creditBounds = await credit.boundingBox();
    expect(legendBounds).toBeTruthy();
    expect(creditBounds).toBeTruthy();
    expect((legendBounds?.y ?? 0) + (legendBounds?.height ?? 0)).toBeLessThan(
      creditBounds?.y ?? 0,
    );

    await page.keyboard.press("Tab");
    const close = legend.getByRole("button", { name: "Zamknij warstwy" });
    await expect(close).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(cadastre).toBeFocused();
    await page.keyboard.press("Space");
    await expect(cadastre).not.toBeChecked();
    await page.keyboard.press("Shift+Tab");
    await expect(close).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(layersButton).toBeFocused();
    await expect(legend).toHaveCount(0);
    await expect(parcel.getByRole("combobox")).toHaveValue("maize");
    await expect(date).toBeVisible();
    await expect(date).toHaveValue("2025-07-12");

    await parcel
      .getByRole("button", { name: "Sprawdź wodę na tej działce" })
      .click();
    const report = page.getByRole("complementary", { name: "Raport" });
    const sources = report.getByRole("button", { name: "Skąd są dane" });
    await sources.click();
    await expect(sources).toHaveAttribute("aria-expanded", "true");
    await layersButton.click();
    await expect(report).toHaveCount(0);
    await expect(legend).toBeVisible();
    await expect(cadastre).not.toBeChecked();
    await page.keyboard.press("Escape");
    await expect(layersButton).toBeFocused();
    await expect(sources).toHaveAttribute("aria-expanded", "true");
    await expect(boundary).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(viewport.width);
  });
}
