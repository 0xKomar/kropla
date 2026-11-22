import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { openMap, openFullReport } from "./open-map";
import type { ParcelReport } from "../src/api/types";

const report = JSON.parse(
  readFileSync(
    new URL(
      "../../backend/kowr_api/demo_data/report_example.json",
      import.meta.url,
    ),
    "utf8",
  ),
) as ParcelReport;
const first = { ...report.parcel, id: "260305_5.0022.1", number: "1" };
const second = { ...report.parcel, id: "260305_5.0022.2", number: "2" };

for (const viewport of [
  { width: 1186, height: 796 },
  { width: 390, height: 844 },
]) {
  test.describe(`combined area at ${viewport.width}px`, () => {
    test.use({
      viewport,
      hasTouch: viewport.width < 500,
      isMobile: viewport.width < 500,
    });
    test("adds and removes parcels and requests a single combined report", async ({
      page,
    }) => {
      await page.route("**/api/parcels/search?*", (route) => {
        const query = new URL(route.request().url()).searchParams.get("q");
        return route.fulfill({ json: query === first.id ? first : second });
      });
      await page.route("**/api/report?*", (route) => {
        const query = new URL(route.request().url()).searchParams;
        expect(query.get("parcel_id")).toBe("combined");
        expect(query.getAll("parcel_ids")).toEqual([first.id, second.id]);
        return route.fulfill({
          json: {
            ...report,
            parcel: { ...first, parcel_ids: [first.id, second.id] },
          },
        });
      });

      await page.goto("/");
      await openMap(page);
      const search = page.getByRole("searchbox", { name: "Numer działki" });
      await search.fill(first.id);
      await page.getByRole("button", { name: "Szukaj działki" }).click();
      await expect(
        page.getByRole("heading", { name: "Działka 1", exact: true }),
      ).toBeVisible();

      await page.getByRole("button", { name: "Dodaj kolejną działkę" }).click();
      await search.fill(first.id);
      await page.getByRole("button", { name: "Szukaj działki" }).click();
      await expect(page.getByRole("alert")).toContainText(
        "Ta działka jest już dodana.",
      );
      await search.fill(second.id);
      await page.getByRole("button", { name: "Szukaj działki" }).click();
      await expect(
        page.getByRole("heading", { name: "Wybrane działki (2)" }),
      ).toBeVisible();
      await expect(
        page.getByText("Wybierz jedną uprawę dla całego obszaru."),
      ).toBeVisible();

      await page
        .getByRole("button", { name: `Usuń działkę 2, ${second.id}` })
        .click();
      await expect(
        page.getByRole("heading", { name: "Działka 1", exact: true }),
      ).toBeVisible();
      await page.getByRole("button", { name: "Dodaj kolejną działkę" }).click();
      await search.fill(second.id);
      await page.getByRole("button", { name: "Szukaj działki" }).click();
      await page
        .getByRole("button", { name: "Sprawdź wodę na całym obszarze" })
        .click();
      await openFullReport(page);
      await expect(
        page.getByRole("heading", { name: "Wspólny obszar · 2 działki" }),
      ).toBeVisible();
      await expect(
        page.getByText(`Działki: ${first.id}, ${second.id}`),
      ).toBeVisible();
    });
  });
}
