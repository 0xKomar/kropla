// Run with Playwright installed in the benchmark environment.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { performance } from "node:perf_hooks";
const require = createRequire(import.meta.url);
const { chromium } = (() => {
  try { return require("playwright"); } catch (error) {
    if (error.code !== "MODULE_NOT_FOUND") throw error;
    return createRequire(new URL("../frontend/package.json", import.meta.url))("@playwright/test");
  }
})();
const [base, parcel, mode = "native", caseFile] = process.argv.slice(2);
if (mode !== "native") throw Error("The browser submits native 1 m reports");
const expected = caseFile && JSON.parse(readFileSync(caseFile)).find(row => row.parcel_id === parcel);
if (caseFile && !expected) throw Error("Parcel missing from frozen sample");
const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || undefined });
try {
  const page = await browser.newPage();
  const result = { parcel, mode, responses: [] };
  let finalResponse;
  let wakeOnFailure;
  const reportFailure = new Promise(resolve => { wakeOnFailure = resolve; });
  page.on("response", response => {
    if (new URL(response.url()).pathname === "/api/report") {
      if (response.status() >= 400) wakeOnFailure(response);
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
    if (process.env.BENCH_DATE) {
      await page.getByRole("button", { name: "Więcej opcji" }).click();
      await page.getByLabel("Data analizy").fill(process.env.BENCH_DATE);
    }
    if (process.env.BENCH_CROP) {
      await page.getByLabel("Co tu rośnie?").selectOption(process.env.BENCH_CROP);
    }
    const reportStart = performance.now();
    await submit.click();
    const complete = page.locator(".report").filter({ has: page.getByText("Raport wodny", { exact: true }) });
    const final = complete.filter({ hasNotText: "Podgląd terenu 5 m" });
    const failed = await Promise.race([
      reportFailure,
      final.getByRole("heading", { name: /^Działka / }).waitFor({ timeout: 180000 }),
    ]);
    if (failed) throw Error(`Report HTTP ${failed.status()}: ${(await failed.text()).slice(0, 250)}`);
    const end = performance.now();
    result.selectionToVisibleSeconds = (end - start) / 1000;
    result.submitToVisibleSeconds = (end - reportStart) / 1000;
    if (!finalResponse) throw Error("Missing final HTTP 200");
    const trial = new URL(base).searchParams.get("trial");
    if (trial && finalResponse.headers()["x-parcel-trial"] !== trial) throw Error("Unexpected worker");
    const report = await finalResponse.json();
    if (report.parcel?.id !== parcel || report.terrain_mode !== mode) {
      throw Error("Unexpected parcel or terrain mode in final response");
    }
    result.crop = report.crop;
    result.analysisDate = report.analysis_date;
    if ((process.env.BENCH_DATE && result.analysisDate !== process.env.BENCH_DATE) ||
        (process.env.BENCH_CROP && result.crop !== process.env.BENCH_CROP)) {
      throw Error("Unexpected date or crop in final report");
    }
    result.nativeSources = report.sources.filter(source => source.id.startsWith("nmt_"));
    if (mode === "native") {
      if (!result.nativeSources.length || result.nativeSources.some(source =>
        source.provider !== "GUGiK" || !/\b1[.,]00 m\b/.test(source.name)
      )) throw Error("Missing original 1 m GUGiK sheet provenance");
      const ids = result.nativeSources.map(source => source.id).sort();
      if (expected && JSON.stringify(ids) !== JSON.stringify(expected.window_sheets.map(sheet => "nmt_" + sheet).sort())) {
        throw Error("Reported sheets differ from frozen window");
      }
    }
    if (process.env.BENCH_REPORT_OUTPUT) writeFileSync(process.env.BENCH_REPORT_OUTPUT, JSON.stringify(report));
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
