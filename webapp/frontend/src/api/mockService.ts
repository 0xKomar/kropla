import { type ApiService, createApiService } from "./client";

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
    chat(query, signal) {
      return createApiService(window.location.origin).chat(query, signal);
    },
  };
}
