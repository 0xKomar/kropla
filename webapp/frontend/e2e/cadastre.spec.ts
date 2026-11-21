import { expect, test } from "@playwright/test";

const blankPng = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAADklEQVR4nGPgr3jGgAIAFgsBbgA5Jr8AAAAASUVORK5CYII=",
  "base64",
);
const boundaryPng = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAEElEQVR4nGPgr3j2nwEZAAAj/QJtwc46xgAAAABJRU5ErkJggg==",
  "base64",
);

test("granice działek są widoczne na obu podkładach, a puste kafle mają osobny stan", async ({
  page,
}) => {
  let outcome: "boundaries" | "empty" | "failed" = "boundaries";
  const requested: URL[] = [];

  await page.route(
    /^https:\/\/(?:tile\.openstreetmap\.org|mapy\.geoportal\.gov\.pl)\//,
    (route) => route.fulfill({ contentType: "image/png", body: blankPng }),
  );
  await page.route(/KrajowaIntegracjaEwidencjiGruntow\?/, async (route) => {
    requested.push(new URL(route.request().url()));
    if (outcome === "failed") await route.abort();
    else {
      await route.fulfill({
        contentType: "image/png",
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Cache-Control": "no-store",
        },
        body: outcome === "empty" ? blankPng : boundaryPng,
      });
    }
  });

  await page.goto("/?mock=1&delay=0");
  const layers = page.getByRole("button", { name: "Warstwy mapy" });
  const cadastre = page.getByRole("switch", { name: /^Granice działek/ });
  const tiles = page.locator(".cadastre-tiles .leaflet-tile-loaded");

  await layers.click();
  await expect(cadastre).toBeChecked();
  await expect(
    page.getByText("Przybliż mapę, aby zobaczyć granice sąsiednich działek"),
  ).toBeVisible();
  expect(requested).toHaveLength(0);

  await layers.click();
  await page.getByRole("searchbox").fill("Zakrzów 271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await expect(
    page.getByRole("heading", { name: "Działka 271/2" }),
  ).toBeVisible();
  await expect.poll(() => tiles.count()).toBeGreaterThan(0);
  expect(requested[0]?.searchParams.get("width")).toBe("1024");
  expect(requested[0]?.searchParams.get("height")).toBe("1024");
  expect(requested[0]?.searchParams.get("crs")).toBe("EPSG:3857");
  expect(requested[0]?.searchParams.get("layers")).toBe(
    "dzialki,numery_dzialek",
  );

  await page.locator(".base-trigger").click();
  await page.getByRole("radio", { name: "Mapa", exact: true }).check();
  await page.keyboard.press("Escape");
  await expect.poll(() => tiles.count()).toBeGreaterThan(0);

  await layers.click();
  await expect(
    page.getByText("Granice z ewidencji gruntów", { exact: true }),
  ).toBeVisible();
  await cadastre.locator("..").click();
  await expect(tiles).toHaveCount(0);

  outcome = "empty";
  await cadastre.locator("..").click();
  await expect(
    page.getByText("Usługa nie zwróciła granic w tym widoku"),
  ).toBeVisible();
  await cadastre.locator("..").click();

  outcome = "failed";
  await cadastre.locator("..").click();
  await expect(
    page.getByText("Źródło granic chwilowo nie odpowiada"),
  ).toBeVisible();
});
