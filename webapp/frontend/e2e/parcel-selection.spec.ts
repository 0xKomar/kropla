import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { openMap, openWorkspaceView } from "./open-map";
import type { ParcelReport, ReportPending } from "../src/api/types";

const report = JSON.parse(
  readFileSync(
    new URL(
      "../../backend/kowr_api/demo_data/report_example.json",
      import.meta.url,
    ),
    "utf8",
  ),
) as ParcelReport;
const first = { ...report.parcel, number: "157/3", id: "260305_5.0022.157/3" };
const next = { ...report.parcel, number: "157/4", id: "260305_5.0022.157/4" };
const partial = {
  status: "processing",
  message: "Analiza w toku.",
  retry_after_seconds: 1,
  partial_report: {
    ...report,
    parcel: first,
    actions: [],
    layers: report.layers.filter((layer) => layer.id === "flow"),
  },
} satisfies ReportPending;

for (const viewport of [
  { width: 1186, height: 796 },
  { width: 390, height: 844 },
]) {
  test.describe(`selecting from an open legend at ${viewport.width}px`, () => {
    const mobile = viewport.width < 500;
    test.use({ viewport, hasTouch: mobile, isMobile: mobile });

    test("keeps the selected draft and replaces report layers only after selecting another parcel", async ({
      page,
    }) => {
      let lookups = 0;
      let analyses = 0;
      let releaseReport = () => {};
      const reportReady = new Promise<void>((resolve) => {
        releaseReport = resolve;
      });
      let releaseLookup = () => {};
      const delayedLookup = new Promise<void>((resolve) => {
        releaseLookup = resolve;
      });
      await page.route("**/api/parcels/at?*", async (route) => {
        lookups++;
        if (lookups === 2) {
          await delayedLookup;
          return route.fulfill({
            status: 502,
            json: { detail: "Ewidencja działek chwilowo nie odpowiada." },
          });
        }
        return route.fulfill({ json: lookups === 1 ? first : next });
      });
      await page.route("**/api/report?*", async (route) => {
        analyses++;
        const query = new URL(route.request().url()).searchParams;
        expect(query.get("parcel_id")).toBe(first.id);
        expect(query.get("crop")).toBe("maize");
        expect(query.get("terrain_mode")).toBe("native");
        expect(query.get("date")).toBe("2025-07-12");
        if (analyses === 1)
          return route.fulfill({ status: 202, json: partial });
        await reportReady;
        return route.fulfill({
          json: {
            ...report,
            parcel: first,
            crop: "maize",
            analysis_date: "2025-07-12",
          },
        });
      });
      await page.goto("/");
      await openMap(page);
      const openLegend = () =>
        page.getByRole("button", { name: "Warstwy mapy" }).click();
      const pickOnMap = () =>
        mobile
          ? page.touchscreen.tap(viewport.width - 65, 190)
          : page.mouse.click(viewport.width - 95, 190);

      const legend = page.getByRole("dialog", { name: "Warstwy i legenda" });
      const parcel = page.getByRole("complementary", { name: "Panel działki" });
      const draftDate = page.getByLabel("Data analizy");
      const layersCount = (count: number) =>
        expect(legend.getByRole("switch")).toHaveCount(count);
      await openLegend();
      await expect(legend.getByText(/^Kliknij działkę/)).toBeVisible();
      await pickOnMap();
      await expect(
        parcel.getByRole("heading", { name: "Działka 157/3" }),
      ).toBeVisible();
      await parcel
        .getByRole("combobox", { name: "Co tu rośnie?" })
        .selectOption("maize");
      await parcel.getByRole("button", { name: "Więcej opcji" }).click();
      await draftDate.fill("2025-07-12");
      await page
        .getByRole("button", { name: "Panel działki", exact: true })
        .click();
      await expect(parcel).toHaveCount(0);

      await openLegend();
      await expect(
        legend.getByRole("heading", { name: "Działka 157/3" }),
      ).toBeVisible();
      await layersCount(8);
      await expect(
        legend.getByText("Miejsca na zbiornik", { exact: true }),
      ).toBeVisible();
      const settings = legend.getByRole("button", {
        name: "Ustawienia działki i analiza",
      });
      await expect(settings).toBeInViewport();
      await settings.click();
      await expect(
        parcel.getByRole("heading", { name: "Działka 157/3" }),
      ).toBeVisible();
      await expect(parcel.getByRole("combobox")).toHaveValue("maize");
      await expect(draftDate).toBeVisible();
      await expect(draftDate).toHaveValue("2025-07-12");
      await parcel
        .getByRole("button", { name: "Sprawdź wodę na tej działce" })
        .click();
      const wait = page.getByRole("heading", { name: "Przygotowuję raport" });
      await expect(wait).toBeVisible();
      await openLegend();
      await expect(
        legend.getByRole("button", { name: "Pokaż postęp analizy" }),
      ).toBeVisible();
      await layersCount(8);
      await legend
        .getByRole("button", { name: "Pokaż postęp analizy" })
        .click();
      releaseReport();
      await expect(wait).toHaveCount(0);
      await openWorkspaceView(page, "map");
      await openLegend();
      await expect(
        legend.getByRole("switch", { name: /^Działki sąsiadów/ }),
      ).toBeVisible();
      await expect(
        legend.getByRole("button", { name: "Ustawienia działki i analiza" }),
      ).toHaveCount(0);

      await pickOnMap();
      await expect(
        page.getByText("Szukam działki…", { exact: true }),
      ).toBeVisible();
      await expect(
        legend.getByRole("switch", { name: /^Działki sąsiadów/ }),
      ).toBeVisible();
      releaseLookup();
      const notice = page.locator(".sheet > .search-error");
      await expect(notice.getByRole("alert")).toContainText(
        "Nie udało się sprawdzić ostatniego kliknięcia.",
      );
      await expect(notice.getByRole("alert")).toContainText(
        "Ewidencja działek chwilowo nie odpowiada.",
      );
      await expect(
        notice.getByRole("button", { name: "Zamknij komunikat" }),
      ).toBeVisible();
      const noticeBox = await notice.boundingBox();
      const legendBox = await legend
        .getByRole("heading", { name: "Warstwy i legenda" })
        .boundingBox();
      expect(
        (noticeBox?.y ?? 0) + (noticeBox?.height ?? 0),
      ).toBeLessThanOrEqual(legendBox?.y ?? 0);
      await expect(
        page.getByText("Szukam działki…", { exact: true }),
      ).toHaveCount(0);
      await page
        .getByRole("button", { name: "Spróbuj ponownie", exact: true })
        .click();
      await expect(
        parcel.getByRole("heading", { name: "Działka 157/4" }),
      ).toBeVisible();
      await openLegend();
      await layersCount(8);
      await expect(
        legend.getByRole("switch", { name: /^Działki sąsiadów/ }),
      ).toHaveCount(0);
      expect(lookups).toBe(3);
    });
  });
}

test("backend status recovers after an initial preview restart", async ({
  page,
}) => {
  let healthChecks = 0;
  let healthy = false;
  await page.route("**/api/health", (route) => {
    healthChecks++;
    return route.fulfill({
      status: healthy ? 200 : 503,
      json: { status: healthy ? "ok" : "starting" },
    });
  });
  await page.goto("/");
  await openMap(page);
  const banner = page.getByText("Serwer chwilowo nie odpowiada", {
    exact: false,
  });
  await expect(banner).toBeVisible();
  healthy = true;
  await expect(banner).toBeHidden();
  expect(healthChecks).toBeGreaterThan(1);
});

test("a failed ID lookup clears the spinner and the same search can be retried", async ({
  page,
}) => {
  let attempts = 0;
  await page.route("**/api/parcels/search?*", (route) => {
    attempts++;
    if (attempts === 1)
      return route.fulfill({
        status: 504,
        json: {
          detail: "Źródło danych o działkach nie odpowiedziało na czas.",
        },
      });
    expect(new URL(route.request().url()).searchParams.get("q")).toBe(first.id);
    return route.fulfill({ json: first });
  });
  await page.goto("/");
  await openMap(page);
  await page.getByRole("searchbox", { name: "Numer działki" }).fill(first.id);
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "nie odpowiedziało na czas",
  );
  await expect(page.getByText("Szukam działki…", { exact: true })).toHaveCount(
    0,
  );
  await page
    .getByRole("button", { name: "Spróbuj ponownie", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Działka 157/3" }),
  ).toBeVisible();
});
