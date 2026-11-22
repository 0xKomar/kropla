import { expect, test } from "@playwright/test";
import { openWorkspaceView } from "./open-map";

const CHECK = "Sprawdź, czy moja działka spełnia warunki";

test("tryb pokazowy sprawdza warunki dopłaty i naboru bez sieci", async ({
  page,
}) => {
  // Mock mode answers every call in the browser: nothing may reach the Exa endpoints.
  const eligibilityRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/funding/eligibility"))
      eligibilityRequests.push(request.url());
  });
  await page.goto("/?mock=1&delay=0");

  await page
    .getByPlaceholder("Wpisz numer działki lub kliknij ją na mapie")
    .fill("Zakrzów 271/2");
  await page.keyboard.press("Enter");
  await page
    .getByRole("button", { name: "Sprawdź wodę na tej działce" })
    .click();
  await openWorkspaceView(page, "actions");
  const report = page.getByRole("main", { name: "Działania i wnioski" });

  // Local calls: verified deadline with its quote behind a disclosure.
  const local = report.getByRole("region", {
    name: /Nabory w twojej okolicy/,
  });
  const well = local.getByRole("listitem").first();
  await expect(
    well.getByText("Termin potwierdzony w treści ogłoszenia"),
  ).toBeVisible();
  await local
    .getByRole("button", { name: /Pokaż zakończone i bez terminu/ })
    .click();
  await expect(
    local.getByText("Termin do sprawdzenia w źródle").first(),
  ).toBeVisible();

  await well.getByRole("button", { name: CHECK }).click();
  await expect(
    well.getByText(/^Czytamy ogłoszenie i sprawdzamy warunki\./),
  ).toBeVisible();
  const wellCriteria = well.getByRole("list", { name: "Warunki naboru" });
  await expect(wellCriteria).toBeVisible({ timeout: 10_000 });
  await expect(
    wellCriteria.getByText("Pytanie do ciebie").first(),
  ).toBeVisible();
  await expect(
    well.getByText(
      /^Sprawdzone automatycznie .*To nie jest decyzja o dotacji\.$/,
    ),
  ).toBeVisible();

  // Catalogue: the windbreak subsidy of action W.
  await report.getByRole("button", { name: /Co warto zrobić/ }).click();
  await report.getByRole("button", { name: /Pas drzew i krzewów/ }).click();
  const windbreak = report.locator("#action-W .funding-item");
  await windbreak.getByRole("button", { name: CHECK }).click();
  const criteria = windbreak.getByRole("list", { name: "Warunki naboru" });
  await expect(criteria).toBeVisible({ timeout: 10_000 });
  await expect(criteria.getByRole("listitem")).toHaveCount(7);
  const size = criteria.getByRole("listitem").nth(2);
  await size.getByRole("button", { name: "Cytat ze źródła" }).click();
  await expect(size.getByText(/co najmniej 0,1 ha/)).toBeVisible();
  await expect(
    size.getByRole("link", { name: /Źródło: gov\.pl/ }),
  ).toHaveAttribute("rel", "noopener noreferrer");

  expect(eligibilityRequests).toEqual([]);
});
