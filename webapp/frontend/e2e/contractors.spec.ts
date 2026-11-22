import { expect, test } from "@playwright/test";
import { openWorkspaceView } from "./open-map";

test("tryb pokazowy pokazuje doradców i firmy dla działania bez sieci", async ({
  page,
}) => {
  // Mock mode answers in the browser: nothing may reach the Exa-backed endpoint.
  const contractorRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/contractors"))
      contractorRequests.push(request.url());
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
  await report.getByRole("button", { name: /Co warto zrobić/ }).click();
  // The first action may already be open.
  const head = report.getByRole("button", {
    name: /Mały zbiornik na działce sąsiada/,
  });
  await expect(head).toBeVisible();
  if ((await head.getAttribute("aria-expanded")) !== "true") await head.click();

  const block = report
    .locator("#action-P1")
    .getByRole("region", { name: "Kto to zrobi w okolicy" });
  await block.getByRole("button", { name: "Kto to zrobi w okolicy?" }).click();

  const advisors = block.getByRole("list", { name: "Bezpłatni doradcy" });
  await expect(advisors.getByRole("listitem")).toHaveCount(2);
  await expect(
    advisors.getByText(
      "Przykład: Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    block.getByText(
      "Lista do porównania, nie rekomendacja. Poproś 2–3 firmy o wycenę.",
    ),
  ).toBeVisible();
  const firms = block.getByRole("list", { name: "Firmy w okolicy" });
  await expect(firms.getByRole("listitem")).toHaveCount(2);
  await expect(
    firms.getByText("Przykładowa firma 1", { exact: true }),
  ).toBeVisible();
  await firms
    .getByRole("listitem")
    .first()
    .getByRole("button", { name: "Cytat ze strony firmy" })
    .click();
  await expect(firms.getByText(/kopanie stawów i zbiorników/)).toBeVisible();
  expect(contractorRequests).toEqual([]);
});
