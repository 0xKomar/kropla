import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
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

test("a mobile user can view available terrain and wait for a full report", async ({
  page,
}) => {
  const partial: ParcelReport = {
    ...zakrzowReport,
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
    return route.fulfill({
      json: { ...zakrzowReport, crop: "maize", analysis_date: "2025-06-10" },
    });
  });

  await page.goto("/");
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
    page.getByText("Raport częściowy", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Brak oceny wody. Analiza nadal trwa."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Czekaj na pełny raport" }),
  ).toBeVisible();
  const boundary = page.locator(
    '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
  );
  await expect(boundary).toHaveCSS("stroke", "rgb(255, 59, 48)");

  const panel = page.getByRole("complementary", { name: "Raport" });
  const frame = await panel.boundingBox();
  expect(frame?.width).toBe(320);
  expect(frame?.y).toBeGreaterThan(270);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );

  await page.getByRole("button", { name: "Czekaj na pełny raport" }).click();
  await expect(page.getByText("Czekam na pełny raport…")).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Co warto zrobić/ }),
  ).toBeVisible();
  expect(attempts).toHaveLength(3);
  for (const url of attempts) {
    expect(url.searchParams.get("parcel_id")).toBe("260305_5.0022.271/2");
    expect(url.searchParams.get("crop")).toBe("maize");
    expect(url.searchParams.get("date")).toBe("2025-06-10");
  }

  await page.getByRole("button", { name: "Warstwy mapy" }).click();
  await expect(
    page.getByRole("dialog", { name: "Warstwy i legenda" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: "Warstwy mapy" }),
  ).toBeFocused();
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
  await page
    .getByRole("searchbox", { name: "Numer działki" })
    .fill("260305_5.0022.271/2");
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();

  await expect(page.getByRole("status")).toHaveText(pending.message);
  await expect(
    page.getByRole("button", { name: "Czekaj na pełny raport" }),
  ).toBeVisible();
  await expect(page.getByText("Raport częściowy", { exact: true })).toHaveCount(
    0,
  );
  await expect(
    page.locator(
      '.leaflet-parcel-pane path[stroke="var(--color-parcel-stroke)"]',
    ),
  ).toBeVisible();
});
