import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { openMap, openFullReport } from "./open-map";
import type { ParcelReport, ReportPending } from "../src/api/types";
const zakrzowReport = JSON.parse(
  readFileSync(
    new URL(
      "../../backend/kowr_api/demo_data/report_example.json",
      import.meta.url,
    ),
    "utf8",
  ),
) as ParcelReport;
const zakrzowParcel = zakrzowReport.parcel;

test.use({ viewport: { width: 320, height: 640 }, hasTouch: true });

test("a mobile user automatically receives the complete native report after two pending responses", async ({
  page,
}) => {
  const partial: ParcelReport = {
    ...zakrzowReport,
    terrain_mode: "native",
    headline: "Dostępne są obserwacje terenu.",
    actions: [],
    partners: [],
    water: {
      ...zakrzowReport.water,
      status: "unavailable",
      summary: "Ocena wody jeszcze trwa.",
      seasons: [],
      assessment_unavailable_reason: "Brak oceny wody. Analiza nadal trwa.",
    },
  };
  const pending: ReportPending = {
    status: "processing",
    message: "Analiza w toku. Możesz sprawdzić dostępne dane.",
    retry_after_seconds: 1,
    partial_report: partial,
  };
  const attempts: URL[] = [];
  await page.route("**/api/parcels/search?*", (route) =>
    route.fulfill({ json: zakrzowParcel }),
  );
  await page.route("**/api/report?*", (route) => {
    attempts.push(new URL(route.request().url()));
    if (attempts.length < 3) {
      return route.fulfill({ status: 202, json: pending });
    }
    const final: ParcelReport = {
      ...zakrzowReport,
      crop: "maize",
      terrain_mode: "native",
      analysis_date: "2025-06-10",
      water: {
        ...zakrzowReport.water,
        crop: "maize",
        current: {
          date: "2025-06-10",
          in_season: true,
          soil_water_pct: 33,
          stress_threshold_pct: 45,
          stress_now: true,
          rain_30d_mm: 26,
          balance_30d_mm: -20,
          balance_30d_normal_mm: null,
        },
      },
      regional_swi: {
        status: "available",
        requested_date: "2025-06-10",
        observed_date: "2025-06-09",
        collection: "swi_europe_1km_daily_v1",
        version: "1.0.3",
        source_url: "https://example.test/copernicus.nc",
        scope: "regional",
        unit: "index_0_to_100",
        nominal_resolution_m: 1000,
        max_age_days: 7,
        cell: {
          id: "103:210",
          longitude: 20.34,
          latitude: 50.12,
          bounds: [20.33, 50.11, 20.35, 50.13],
        },
        swi010: 38,
        swi020: 41.5,
        qflag010: 96,
        qflag020: 97,
        ssf: 1,
        recent: [
          {
            observed_date: "2025-06-05",
            swi010: null,
            swi020: 41,
            qflag010: 40,
            qflag020: 97,
            ssf: 1,
          },
        ],
      },
    };
    return route.fulfill({ json: final });
  });

  await page.goto("/");
  await openMap(page);
  await page
    .getByRole("searchbox", { name: "Numer działki" })
    .fill("260305_5.0022.271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await page
    .getByRole("combobox", { name: "Co tu rośnie?" })
    .selectOption("maize");
  await page.getByRole("button", { name: "Więcej opcji" }).click();
  await page.locator('input[type="date"]').fill("2025-06-10");
  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();

  await expect(
    page.getByRole("heading", { name: "Przygotowuję raport" }),
  ).toBeVisible();
  await expect(page.locator(".report")).toHaveCount(0);
  await expect(page.getByText(partial.headline)).toHaveCount(0);
  const swi = page.getByRole("region", { name: "Wilgotność w okolicy (SWI)" });
  const boundary = page.locator(
    '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
  );
  await expect(boundary).toHaveCSS("stroke", "rgb(20, 20, 20)");

  const panel = page.getByRole("complementary", { name: "Panel działki" });
  const frame = await panel.boundingBox();
  expect(frame?.width).toBe(320);
  expect(frame?.y).toBeGreaterThan(270);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );

  const workspace = page.getByRole("main", { name: "Pulpit" });
  await workspace.getByText("Dane satelitarne dla uprawy").click();
  await expect(
    workspace.getByText(/Kukurydza.*model wskazuje stres wodny.*Wzrost SWI/),
  ).toBeVisible();
  await openFullReport(page);
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Historia wody na działce" }).click();
  await expect(swi.getByText(/odczyt z 9 czerwca 2025/i)).toBeVisible();
  await expect(
    swi.getByText(/5 czerwca 2025.*9 czerwca 2025.*\+0,5 pkt/),
  ).toBeVisible();
  expect(attempts).toHaveLength(3);
  for (const url of attempts) {
    expect(url.searchParams.get("parcel_id")).toBe("260305_5.0022.271/2");
    expect(url.searchParams.get("crop")).toBe("maize");
    expect(url.searchParams.get("date")).toBe("2025-06-10");
    expect(url.searchParams.get("terrain_mode")).toBe("native");
  }

  await page.getByRole("button", { name: "Warstwy mapy" }).click();
  await expect(
    page.getByRole("dialog", { name: "Warstwy i legenda" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: "Warstwy mapy" }),
  ).toBeFocused();
  await page.emulateMedia({ media: "print" });
  await expect(page.getByText(/Podgląd terenu 5 m/)).toHaveCount(0);
  await expect(swi.getByText(/41,5 \/ 100/)).toBeVisible();
  await expect(
    swi.getByRole("link", { name: /Źródło: Copernicus/ }),
  ).toBeVisible();
});

test("a pending report without terrain keeps the selected parcel visible", async ({
  page,
}) => {
  const pending: ReportPending = {
    status: "processing",
    message: "Analiza w toku. Na razie dostępna jest granica działki.",
    retry_after_seconds: 3,
    partial_report: null,
  };
  await page.route("**/api/parcels/search?*", (route) =>
    route.fulfill({ json: zakrzowParcel }),
  );
  await page.route("**/api/report?*", (route) =>
    route.fulfill({ status: 202, json: pending }),
  );

  await page.goto("/");
  await openMap(page);
  await page
    .getByRole("searchbox", { name: "Numer działki" })
    .fill("260305_5.0022.271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();

  await expect(
    page.getByRole("heading", { name: "Przygotowuję raport" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Przerwij oczekiwanie" }),
  ).toBeVisible();
  await expect(page.getByText("Raport częściowy", { exact: true })).toHaveCount(
    0,
  );
  await expect(
    page.locator(
      '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
    ),
  ).toBeVisible();
  await page.getByRole("button", { name: "Przerwij oczekiwanie" }).click();
  await expect(
    page.getByRole("button", { name: "Sprawdź wodę na tej działce" }),
  ).toBeVisible();
});
