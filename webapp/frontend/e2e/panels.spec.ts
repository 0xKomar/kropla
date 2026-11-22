import { expect, test } from "@playwright/test";
import { openMap, openWorkspaceView } from "./open-map";

for (const viewport of [
  { width: 1500, height: 810 },
  { width: 320, height: 640 },
]) {
  test(`one Atlas panel at a time and draft preserved at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/?mock=1&delay=0");
    await openMap(page);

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
    const settings = legend.getByRole("button", {
      name: "Ustawienia działki i analiza",
    });
    await page.keyboard.press("Tab");
    await expect(settings).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(cadastre).toBeFocused();
    await page.keyboard.press("Space");
    await expect(cadastre).not.toBeChecked();
    await page.keyboard.press("Shift+Tab");
    await expect(settings).toBeFocused();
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
    const sources = page.getByText("Źródła i ograniczenia", { exact: true });
    await sources.click();
    await expect(
      page.getByRole("heading", { name: "Ograniczenia" }),
    ).toBeVisible();
    await openWorkspaceView(page, "map");
    await expect(page.locator(".ws")).toHaveCount(0);
    await layersButton.click();

    await expect(legend).toBeVisible();
    await expect(cadastre).not.toBeChecked();
    await page.keyboard.press("Escape");
    await expect(layersButton).toBeFocused();
    await expect(sources).toHaveCount(0);
    await expect(boundary).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(viewport.width);
  });
}

for (const viewport of [
  { width: 1186, height: 796 },
  { width: 390, height: 844 },
]) {
  test(`long layer legend stays in place when switching a layer at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: "reduce" });
    // The report legend test does not require upstream tile or font traffic.
    await page.route("https://**/*", (route) => route.abort());
    await page.goto("/?mock=1&delay=0");
    await openMap(page);
    await page
      .getByRole("searchbox", { name: "Numer działki" })
      .fill("260305_5.0022.271/2");
    await page.getByRole("button", { name: "Szukaj działki" }).click();
    await page
      .getByRole("button", { name: "Sprawdź wodę na tej działce" })
      .click();
    await openWorkspaceView(page, "map");
    await expect(
      page.getByRole("application", { name: /^Mapa/ }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Warstwy mapy" }).click();

    const legend = page.getByRole("dialog", { name: "Warstwy i legenda" });
    const heading = legend.getByRole("heading", { name: "Warstwy i legenda" });
    const close = legend.getByRole("button", { name: "Zamknij warstwy" });
    const cadastre = legend.getByRole("switch", { name: "Granice działek" });
    const label = legend.getByText("Działki sąsiadów", { exact: true });
    const toggle = legend.getByRole("switch", { name: /^Działki sąsiadów/ });

    // The cadastral provider's changing status text can reflow the scrollable
    // legend independently of clicking a local vector layer.
    await legend.getByText("Granice działek", { exact: true }).click();
    await expect(cadastre).not.toBeChecked();
    await expect(
      legend.getByText(
        /^(Działki z ewidencji gruntów|Przybliż mapę, aby zobaczyć granice sąsiednich działek)/,
      ),
    ).toBeVisible();
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
    await toggle.evaluate(async (element) => {
      const pane = element.closest(".layers-panel");
      const row = element.closest(".switch-row");
      if (!pane || !row) throw new Error("Expected switch in the layer legend");
      const bounds = row.getBoundingClientRect();
      pane.scrollTop +=
        bounds.top +
        bounds.height / 2 -
        pane.getBoundingClientRect().top -
        pane.clientHeight / 2;
      await new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      );
    });
    await expect(toggle).toBeInViewport({ ratio: 1 });
    await expect(label).toBeInViewport({ ratio: 1 });
    await expect(heading).toBeInViewport();
    const measure = () =>
      label.evaluate((element) => {
        const pane = element.closest(".layers-panel");
        const shell = element.closest(".sheet");
        const header = pane?.querySelector("h2");
        if (!pane || !shell || !header)
          throw new Error("Expected complete layer legend");
        return {
          paneScroll: pane.scrollTop,
          shellScroll: shell.scrollTop,
          headingY: header.getBoundingClientRect().y,
          labelY: element.getBoundingClientRect().y,
        };
      });
    const original = await measure();
    expect(original.paneScroll).toBeGreaterThan(0);
    expect(original.shellScroll).toBe(0);

    for (const gesture of ["click", "Space", "click"] as const) {
      const before = await toggle.isChecked();
      if (gesture === "click") await label.click();
      else await page.keyboard.press(gesture);
      await expect(toggle).toHaveJSProperty("checked", !before);
      await expect(toggle).toBeFocused();
      await expect(heading).toBeInViewport();
      await expect(close).toBeInViewport();
      await expect(label).toBeInViewport();
      const next = await measure();
      expect(next.shellScroll).toBe(0);
      expect(next.headingY).toBeCloseTo(original.headingY, 1);
      // Chromium can adjust the inner scroll by one text line around focus.
      // The regression scrolled the outer sheet and moved the legend off-screen.
      expect(Math.abs(next.paneScroll - original.paneScroll)).toBeLessThan(20);
      expect(Math.abs(next.labelY - original.labelY)).toBeLessThan(20);
    }
  });
}
