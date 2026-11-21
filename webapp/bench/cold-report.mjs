// Run with Playwright installed in the benchmark environment.
import { chromium } from "playwright";
import { performance } from "node:perf_hooks";
const [base, parcel] = process.argv.slice(2);
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const result = { parcel, responses: [] };
  let finalResponse;
  page.on("response", response => {
    if (new URL(response.url()).pathname === "/api/report") {
      if (response.status() === 200) finalResponse = response;
      result.responses.push([response.status(), response.headers()["server-timing"]]);
    }
  });
  await page.goto(base, { waitUntil: "domcontentloaded" });
  await page.getByRole("searchbox", { name: "Numer działki" }).fill(parcel);
  const start = performance.now();
  await page.getByRole("button", { name: "Szukaj działki" }).click();
  try {
    const submit = page.getByRole("button", { name: "Sprawdź wodę na tej działce" });
    await submit.waitFor({ timeout: 30000 });
    const reportStart = performance.now();
    await submit.click();
    const final = page.locator(".report").filter({ hasText: "Podgląd terenu 5 m" }).filter({ hasNotText: "Raport częściowy" });
    const more = page.getByRole("button", { name: "Czekaj na pełny raport" });
    await final.or(more).first().waitFor({ timeout: 50000 });
    if (await more.isVisible()) await more.click();
    await final.waitFor({ timeout: 180000 });
    const end = performance.now();
    result.selectionToVisibleSeconds = (end - start) / 1000;
    result.submitToVisibleSeconds = (end - reportStart) / 1000;
    if (!finalResponse) throw Error("Missing final HTTP 200");
    const report = await finalResponse.json();
    if (report.parcel?.id !== parcel || report.terrain_mode !== "overview") {
      throw Error("Unexpected parcel or terrain mode in final response");
    }
    result.within30Seconds = result.selectionToVisibleSeconds < 30;
    result.waterStatus = report.water.status;
    result.seasons = report.water.seasons.length;
    result.omittedSeasons = report.water.omitted_season_years;
    result.waterAssessmentUnavailable = report.water.assessment_unavailable_reason;
    result.swiStatus = report.regional_swi?.status ?? "missing";
    result.swiReason = report.regional_swi?.reason ?? null;
  } catch (error) {
    result.error = error.message;
    result.screen = (await page.locator("body").innerText()).slice(0, 1400);
    process.exitCode = 1;
  }
  console.log(JSON.stringify(result));
  if (!result.within30Seconds || result.waterStatus !== "available" || result.seasons !== 10) {
    process.exitCode = 1;
  }
} finally {
  await browser.close();
}
