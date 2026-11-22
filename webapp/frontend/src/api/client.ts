import createClient from "openapi-fetch";
import type { paths } from "./schema";
import type {
  ContractorKind,
  Crop,
  CropCode,
  EligibilityCheck,
  EligibilityRequest,
  EligibilityStart,
  LocalFunding,
  NearbyContractors,
  ParcelSummary,
  PolaChatRequest,
  PolaChatResponse,
  ReportResult,
  TerrainMode,
} from "./types";

export type ApiErrorKind =
  | "not_found"
  | "bad_request"
  | "unavailable"
  | "network"
  | "aborted";

const messages: Record<ApiErrorKind, string> = {
  not_found: "Nie znaleźliśmy tu działki.",
  bad_request: "Coś jest nie tak z podanymi danymi.",
  unavailable:
    "Jedno ze źródeł danych chwilowo nie odpowiada. Spróbuj ponownie za chwilę.",
  network: "Brak połączenia z serwerem. Sprawdź internet i spróbuj ponownie.",
  aborted: "Przerwano.",
};

export class ApiRequestError extends Error {
  readonly kind: ApiErrorKind;

  constructor(kind: ApiErrorKind, detail?: string) {
    super(detail ?? messages[kind]);
    this.kind = kind;
    this.name = "ApiRequestError";
  }
}

export interface ReportQuery {
  parcelId: string;
  parcelIds?: string[];
  crop: CropCode;
  /** ISO date (YYYY-MM-DD); omitted means today. */
  date?: string;
  terrainMode?: TerrainMode;
}

/** Everything the interface needs from the backend. */
export interface ApiService {
  crops(signal?: AbortSignal): Promise<Crop[]>;
  parcelAt(
    lon: number,
    lat: number,
    signal?: AbortSignal,
  ): Promise<ParcelSummary>;
  searchParcel(query: string, signal?: AbortSignal): Promise<ParcelSummary>;
  report(query: ReportQuery, signal?: AbortSignal): Promise<ReportResult>;
  /** Live search for subsidy calls near the parcel; loaded after the report. */
  localFunding(
    parcelId: string,
    signal?: AbortSignal,
    analysisDate?: string,
  ): Promise<LocalFunding>;
  /** Starts the "Czy się kwalifikuję?" check of one call; poll `eligibility` for the result. */
  startEligibility(
    request: EligibilityRequest,
    signal?: AbortSignal,
  ): Promise<EligibilityStart>;
  eligibility(runId: string, signal?: AbortSignal): Promise<EligibilityCheck>;
  /** "Kto to zrobi w okolicy": advisors and nearby firms for one action, loaded on demand. */
  contractors(
    parcelId: string,
    kind: ContractorKind,
    signal?: AbortSignal,
  ): Promise<NearbyContractors>;
  chat(query: PolaChatRequest, signal?: AbortSignal): Promise<PolaChatResponse>;
}

function kindForStatus(status: number): ApiErrorKind {
  if (status === 404) return "not_found";
  if (status === 400 || status === 422) return "bad_request";
  return "unavailable";
}

function detailOf(error: unknown): string | undefined {
  if (error && typeof error === "object" && "detail" in error) {
    const { detail } = error as { detail: unknown };
    if (typeof detail === "string") return detail;
  }
  return undefined;
}

/**
 * Resolves an openapi-fetch call to its data or a friendly error. The caller states the
 * contract type explicitly (openapi-fetch widens tuples such as `centroid` to arrays).
 */
async function unwrap<T>(
  call: Promise<{ data?: unknown; error?: unknown; response: Response }>,
  signal?: AbortSignal,
  showGatewayDetail = false,
): Promise<T> {
  let result: Awaited<typeof call>;
  try {
    result = await call;
  } catch {
    if (signal?.aborted) throw new ApiRequestError("aborted");
    throw new ApiRequestError("network");
  }
  const { data, error, response } = result;
  if (data !== undefined && response.ok) return data as T;
  const showDetail =
    [404, 422, 429, 503, 504].includes(response.status) ||
    (showGatewayDetail && response.status === 502);
  const detail = showDetail ? detailOf(error) : undefined;
  throw new ApiRequestError(kindForStatus(response.status), detail);
}

export function createApiService(
  baseUrl: string,
  request: typeof fetch = (...args) => fetch(...args),
): ApiService {
  const client = createClient<paths>({ baseUrl, fetch: request });

  return {
    crops: (signal) =>
      unwrap<Crop[]>(
        client.GET("/api/crops", { signal: signal ?? null }),
        signal,
      ),
    parcelAt: (lon, lat, signal) =>
      unwrap<ParcelSummary>(
        client.GET("/api/parcels/at", {
          params: { query: { lon, lat } },
          signal: signal ?? null,
        }),
        signal,
        true,
      ),
    searchParcel: (q, signal) =>
      unwrap<ParcelSummary>(
        client.GET("/api/parcels/search", {
          params: { query: { q } },
          signal: signal ?? null,
        }),
        signal,
        true,
      ),
    report: ({ parcelId, parcelIds, crop, date, terrainMode }, signal) =>
      unwrap<ReportResult>(
        client.GET("/api/report", {
          params: {
            query: {
              parcel_id:
                parcelIds && parcelIds.length > 1 ? "combined" : parcelId,
              crop,
              ...(date ? { date } : {}),
              ...(terrainMode ? { terrain_mode: terrainMode } : {}),
              ...(parcelIds && parcelIds.length > 1
                ? { parcel_ids: parcelIds }
                : {}),
            },
          },
          signal: signal ?? null,
        }),
        signal,
        true,
      ),
    localFunding: (parcelId, signal, analysisDate) =>
      unwrap<LocalFunding>(
        client.GET("/api/funding/local", {
          params: {
            query: {
              parcel_id: parcelId,
              ...(analysisDate ? { date: analysisDate } : {}),
            },
          },
          signal: signal ?? null,
        }),
        signal,
      ),
    startEligibility: (request, signal) =>
      unwrap<EligibilityStart>(
        client.POST("/api/funding/eligibility", {
          body: request,
          signal: signal ?? null,
        }),
        signal,
      ),
    eligibility: (runId, signal) =>
      unwrap<EligibilityCheck>(
        client.GET("/api/funding/eligibility/{run_id}", {
          params: { path: { run_id: runId } },
          signal: signal ?? null,
        }),
        signal,
      ),
    contractors: (parcelId, kind, signal) =>
      unwrap<NearbyContractors>(
        client.GET("/api/contractors", {
          params: { query: { parcel_id: parcelId, kind } },
          signal: signal ?? null,
        }),
        signal,
      ),
    chat: (query, signal) =>
      unwrap<PolaChatResponse>(
        client.POST("/api/pola/chat", { body: query, signal: signal ?? null }),
        signal,
        true,
      ),
  };
}
