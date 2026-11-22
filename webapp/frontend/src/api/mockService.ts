import { isoDay } from "../lib/format";
import { ApiRequestError, type ApiService, createApiService } from "./client";
import type { EligibilityRequest } from "./types";

function wait(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    });
  });
}

/**
 * Dev-only service (`?mock=1`): every lookup resolves to the Zakrzów demo parcel.
 * The fixture is loaded lazily so it never ships in the normal code path.
 */
export function createMockService(reportDelayMs = 6000): ApiService {
  const fixture = () => import("../mocks/zakrzowReport");
  const eligibilityFixture = () => import("../mocks/eligibilityChecks");
  // Example checks finish after a few polls (one with `delay=0`), like a short agent run.
  const pollsUntilDone = reportDelayMs < 1000 ? 1 : 3;
  const runs = new Map<
    string,
    { request: EligibilityRequest; polls: number }
  >();

  return {
    async crops() {
      return (await fixture()).mockCrops;
    },
    async parcelAt(_lon, _lat, signal) {
      await wait(300, signal);
      return (await fixture()).zakrzowParcel;
    },
    async searchParcel(_query, signal) {
      await wait(300, signal);
      return (await fixture()).zakrzowParcel;
    },
    async report({ crop, date }, signal) {
      await wait(reportDelayMs, signal);
      const { zakrzowReport } = await fixture();
      return {
        ...zakrzowReport,
        crop,
        analysis_date: date ?? zakrzowReport.analysis_date,
      };
    },
    async localFunding(_parcelId, signal) {
      await wait(Math.min(reportDelayMs, 1500), signal);
      return (await import("../mocks/skalbmierzLocalFunding"))
        .skalbmierzLocalFunding;
    },
    async startEligibility(request, signal) {
      await wait(Math.min(reportDelayMs, 400), signal);
      const runId = (runs.size + 1).toString(16).padStart(24, "0");
      runs.set(runId, { request, polls: 0 });
      const { previewCriteria } = await eligibilityFixture();
      return {
        run_id: runId,
        status: "running",
        criteria_preview: previewCriteria(request),
        note: null,
      };
    },
    async eligibility(runId, signal) {
      await wait(Math.min(reportDelayMs, 200), signal);
      const run = runs.get(runId);
      if (!run) throw new ApiRequestError("not_found");
      run.polls += 1;
      const { mockEligibilityCheck, previewCriteria } =
        await eligibilityFixture();
      const done = mockEligibilityCheck(run.request, runId, isoDay(new Date()));
      if (run.polls >= pollsUntilDone) return done;
      return {
        ...done,
        status: "running",
        criteria: previewCriteria(run.request),
        open_from: null,
        open_to: null,
        summary: null,
        note: null,
      };
    },
    async contractors(_parcelId, kind, signal) {
      await wait(Math.min(reportDelayMs, 900), signal);
      return (await import("../mocks/contractors")).mockContractors(kind);
    },
    chat(query, signal) {
      return createApiService(window.location.origin).chat(query, signal);
    },
  };
}
