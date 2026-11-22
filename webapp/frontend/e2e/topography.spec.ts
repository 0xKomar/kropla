import { expect, test } from "@playwright/test";
import { openMap, openWorkspaceView } from "./open-map";

const image = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAEElEQVR4nGPgr3j2nwEZAAAj/QJtwc46xgAAAABJRU5ErkJggg==",
  "base64",
);

for (const width of [1400, 390]) {
  test(`topography is independent of parcel/report and Mapa is the default at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    const tiles: URL[] = [];
    let unavailable = false;
    const failedTiles: URL[] = [];
    await page.route(
      /^https:\/\/(?:tile\.openstreetmap\.org|mapy\.geoportal\.gov\.pl|integracja\.gugik\.gov\.pl)\//,
      async (route) => {
        const url = new URL(route.request().url());
        tiles.push(url);
        if (unavailable && url.pathname.includes("kompozycja_BDOT10k")) {
          failedTiles.push(url);
          await route.abort();
          return;
        }
        await route.fulfill({
          contentType: "image/png",
          headers: { "Access-Control-Allow-Origin": "*" },
          body: image,
        });
      },
    );
    await page.goto("/?mock=1&delay=0");
    await openMap(page);
    const button = page.getByRole("button", { name: "Warstwy mapy" });
    const legend = page.getByRole("dialog", { name: "Warstwy i legenda" });
    const label = (name: string) => legend.getByText(name, { exact: true });
    const bdot = () =>
      tiles.filter((url) => url.pathname.includes("kompozycja_BDOT10k"));
    const photos = () => tiles.filter((url) => url.pathname.includes("/ORTO/"));
    await expect(page.locator(".base-label")).toHaveText("Mapa");
    await button.click();
    await label("Drogi").click();
    await label("Rowy i cieki").click();
    await expect(page.locator(".topography-main-rivers")).toBeVisible();
    await expect
      .poll(() => tiles.some((url) => url.pathname.includes("/GDDKiA/")))
      .toBe(true);
    expect(bdot()).toHaveLength(0);

    await button.click();
    await page.getByRole("searchbox").fill("260305_5.0022.271/2");
    await page.getByRole("button", { name: "Szukaj działki" }).click();
    await expect(
      page.getByRole("heading", { name: "Działka 271/2" }),
    ).toBeVisible();
    await expect.poll(() => bdot().length).toBeGreaterThan(0);
    await expect(page.locator(".topography-bdot")).toHaveCount(1);
    expect(bdot().at(-1)?.searchParams.get("layers")).toEqual(
      expect.stringContaining("rz"),
    );
    expect(bdot().at(-1)?.searchParams.get("layers")).toEqual(
      expect.stringContaining("JDrG"),
    );
    expect(bdot().at(-1)?.searchParams.get("width")).toBe("512");
    expect(photos()).toHaveLength(0);

    await button.click();
    await label("Kolej").click();
    await expect
      .poll(() => bdot().at(-1)?.searchParams.get("layers"))
      .toContain("LKZel");
    await label("Drogi").click();
    await expect
      .poll(() => bdot().at(-1)?.searchParams.get("layers"))
      .not.toContain("JDrG");
    await expect(page.locator(".topography-bdot")).toHaveCount(1);
    await button.click();
    await page
      .getByRole("button", { name: "Sprawdź wodę na tej działce" })
      .click();
    await openWorkspaceView(page, "map");
    await expect(
      page.getByRole("application", { name: /^Mapa/ }),
    ).toBeVisible();
    await button.click();
    await expect(label("Drogi")).toHaveCount(1);
    await expect(label("Rowy i cieki")).toHaveCount(1);
    await expect(label("Stawy i inne wody")).toHaveCount(1);
    await expect(label("Kolej")).toHaveCount(1);

    const roads = legend.getByRole("switch", { name: /^Drogi/ });
    if (!(await roads.isChecked())) await label("Drogi").click();
    // Request a fresh WMS composition even if Chromium reused earlier road tiles.
    unavailable = true;
    await label("Budynki").click();
    await expect
      .poll(() =>
        failedTiles.some((url) =>
          url.searchParams.get("layers")?.includes("JDrG"),
        ),
      )
      .toBe(true);
    await expect(label("Drogi").locator("..")).toContainText(
      "Widoczne dane z raportu",
    );
    await expect(
      page.locator(".leaflet-tile-pane img[src*='openstreetmap']"),
    ).not.toHaveCount(0);
    await button.click();
    await page.locator(".base-trigger").click();
    await page.getByRole("radio", { name: "Ortofotomapa" }).check();
    await expect.poll(() => photos().length).toBeGreaterThan(0);
  });
}
