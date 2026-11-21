import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiRequestError,
  type ApiService,
  createApiService,
} from "./api/client";
import { isApiHealthy } from "./api/health";
import { createMockService } from "./api/mockService";
import type {
  Action,
  Crop,
  CropCode,
  Finding,
  Geometry,
  ParcelReport,
  ParcelSummary,
  Partner,
  Risk,
} from "./api/types";
import { cropFallbackLabels, isoDay } from "./lib/format";
import type { BaseMapId, OverlayState } from "./map/baseLayers";
import {
  type FocusRequest,
  type MapHandle,
  MapView,
  mapLayersOf,
} from "./map/MapView";
import { ErrorNotice, HintCard } from "./panel/Notices";
import { ParcelCard } from "./panel/ParcelCard";
import { ProgressSteps } from "./panel/ProgressSteps";
import { ReportPanel } from "./report/ReportPanel";
import { LayersPopover } from "./ui/LayersPopover";
import { MapControls } from "./ui/MapControls";
import { SearchBar } from "./ui/SearchBar";
import { Sheet, type SheetSnap } from "./ui/Sheet";

type View =
  | { name: "intro" }
  | { name: "parcel" }
  | { name: "loading"; startedAt: number }
  | { name: "report" }
  | { name: "error"; message: string; retry?: () => void };

const HINT_KEY = "woda-na-dzialce:hint-dismissed";
const DEFAULT_CROP: CropCode = "winter_wheat";
/** Give up on a report after this long and offer a retry. */
const REPORT_TIMEOUT_MS = 150_000;

function readHintDismissed(): boolean {
  try {
    return window.localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return false;
  }
}

function storeHintDismissed() {
  try {
    window.localStorage.setItem(HINT_KEY, "1");
  } catch {
    // Storage may be blocked; the hint simply shows again next time.
  }
}

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiRequestError) return error.message;
  return fallback;
}

function isAbort(error: unknown, signal: AbortSignal): boolean {
  return (
    signal.aborted ||
    (error instanceof ApiRequestError && error.kind === "aborted") ||
    (error instanceof DOMException && error.name === "AbortError")
  );
}

const fallbackCrops: Crop[] = Object.entries(cropFallbackLabels).map(
  ([code, label]) => ({ code: code as CropCode, label }),
);

function useApi(): { api: ApiService; isDemo: boolean } {
  return useMemo(() => {
    const params = new URLSearchParams(window.location.search);
    if (import.meta.env.DEV && params.has("mock")) {
      const delay = Number(params.get("delay") ?? "6000");
      return {
        api: createMockService(Number.isFinite(delay) ? delay : 6000),
        isDemo: true,
      };
    }
    return { api: createApiService(window.location.origin), isDemo: false };
  }, []);
}

export function App() {
  const { api, isDemo } = useApi();
  const mapHandle = useRef<MapHandle>(null);
  const requestRef = useRef<AbortController | null>(null);

  const [view, setView] = useState<View>({ name: "intro" });
  const [hintVisible, setHintVisible] = useState(() => !readHintDismissed());
  const [crops, setCrops] = useState<Crop[]>(fallbackCrops);
  const [crop, setCrop] = useState<CropCode>(DEFAULT_CROP);
  const [date, setDate] = useState(() => isoDay(new Date()));
  const [parcel, setParcel] = useState<ParcelSummary | null>(null);
  const [report, setReport] = useState<ParcelReport | null>(null);
  const [lookupPending, setLookupPending] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [apiDown, setApiDown] = useState(false);

  const [baseMap, setBaseMap] = useState<BaseMapId>("photo");
  const [overlays, setOverlays] = useState<OverlayState>({
    cadastre: true,
    soil: false,
  });
  const [zoom, setZoom] = useState(6);
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>(
    {},
  );
  const [focus, setFocus] = useState<FocusRequest | null>(null);
  const [highlight, setHighlight] = useState<Geometry | null>(null);
  const [expandedActionId, setExpandedActionId] = useState<string | null>(null);
  const [scrollRequest, setScrollRequest] = useState(0);
  const [snap, setSnap] = useState<SheetSnap>("half");

  // Crops and a quiet health check.
  useEffect(() => {
    const controller = new AbortController();
    api
      .crops(controller.signal)
      .then((list) => {
        if (list.length > 0) setCrops(list);
      })
      .catch(() => undefined);
    if (!isDemo) {
      isApiHealthy(window.location.origin, controller.signal)
        .then((healthy) => {
          if (!controller.signal.aborted) setApiDown(!healthy);
        })
        .catch(() => {
          if (!controller.signal.aborted) setApiDown(true);
        });
    }
    return () => controller.abort();
  }, [api, isDemo]);

  const startRequest = () => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    return controller;
  };

  const selectParcel = useCallback((found: ParcelSummary) => {
    setParcel(found);
    setHighlight(null);
    setSearchError(null);
    setView({ name: "parcel" });
    setSnap("half");
  }, []);

  const lookUp = (load: (signal: AbortSignal) => Promise<ParcelSummary>) => {
    const controller = startRequest();
    setLookupPending(true);
    setSearchError(null);
    load(controller.signal)
      .then((found) => {
        if (!controller.signal.aborted) selectParcel(found);
      })
      .catch((error: unknown) => {
        if (isAbort(error, controller.signal)) return;
        setSearchError(
          error instanceof ApiRequestError && error.kind === "not_found"
            ? "Nie znaleźliśmy takiej działki. Spróbuj np. „Zakrzów 271/2” albo kliknij ją na mapie."
            : errorMessage(error, "Nie udało się wyszukać działki."),
        );
      })
      .finally(() => {
        if (requestRef.current === controller) setLookupPending(false);
      });
  };

  const handleMapClick = (lon: number, lat: number) => {
    if (view.name === "loading") return;
    lookUp((signal) => api.parcelAt(lon, lat, signal));
  };

  const handleSearch = (query: string) =>
    lookUp((signal) => api.searchParcel(query, signal));

  const runReport = (
    target: ParcelSummary,
    cropCode: CropCode,
    day: string,
  ) => {
    const controller = startRequest();
    setLookupPending(false);
    setView({ name: "loading", startedAt: Date.now() });
    setSnap("half");
    const today = isoDay(new Date());
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, REPORT_TIMEOUT_MS);
    api
      .report(
        {
          parcelId: target.id,
          crop: cropCode,
          ...(day && day !== today ? { date: day } : {}),
        },
        controller.signal,
      )
      .then((result) => {
        if (controller.signal.aborted) return;
        setReport(result);
        setParcel(result.parcel);
        setVisibleLayers(
          Object.fromEntries(
            result.layers.map((layer) => [layer.id, layer.visible]),
          ),
        );
        const first = [...result.actions].sort(
          (a, b) => a.priority - b.priority,
        )[0];
        setExpandedActionId(first?.id ?? null);
        setHighlight(null);
        setView({ name: "report" });
      })
      .catch((error: unknown) => {
        if (isAbort(error, controller.signal) && !timedOut) return;
        setView({
          name: "error",
          message: timedOut
            ? "Analiza trwa dłużej niż zwykle – źródła danych odpowiadają wolno. Spróbuj ponownie za chwilę."
            : errorMessage(
                error,
                "Nie udało się przygotować raportu. Spróbuj ponownie.",
              ),
          retry: () => runReport(target, cropCode, day),
        });
      })
      .finally(() => clearTimeout(timer));
  };

  const cancel = () => {
    requestRef.current?.abort();
    setView(parcel ? { name: "parcel" } : { name: "intro" });
  };

  const closePanel = () => {
    requestRef.current?.abort();
    setParcel(null);
    setReport(null);
    setHighlight(null);
    setVisibleLayers({});
    setView({ name: "intro" });
  };

  const showLayers = (ids: string[], show: boolean) =>
    setVisibleLayers((current) => ({
      ...current,
      ...Object.fromEntries(ids.map((id) => [id, show])),
    }));

  const flyTo = (geometries: Geometry[], maxZoom?: number) => {
    if (geometries.length === 0) return;
    setFocus((current) => ({
      key: (current?.key ?? 0) + 1,
      geometries,
      ...(maxZoom ? { maxZoom } : {}),
    }));
    setSnap("peek");
  };

  const layerGeometries = (ids: string[]) =>
    (report?.layers ?? [])
      .filter((layer) => ids.includes(layer.id))
      .flatMap((layer) => layer.data.features.map((f) => f.geometry));

  const showAction = (action: Action) => {
    setExpandedActionId(action.id);
    showLayers(action.layer_ids ?? [], true);
    setHighlight(null);
    if (action.location) flyTo([action.location], 18);
    else flyTo(layerGeometries(action.layer_ids ?? []));
  };

  const showFinding = (finding: Finding) => {
    showLayers(finding.layer_ids ?? [], true);
    setHighlight(null);
    flyTo(layerGeometries(finding.layer_ids ?? []));
  };

  const showPartner = (partner: Partner) => {
    if (!partner.geometry) return;
    setHighlight(partner.geometry);
    flyTo([partner.geometry], 18);
  };

  const toggleRisk = (risk: Risk, show: boolean) => {
    showLayers(risk.layer_ids ?? [], show);
    if (show) flyTo(layerGeometries(risk.layer_ids ?? []));
  };

  const handlePinClick = (actionId: string) => {
    setExpandedActionId(actionId);
    setScrollRequest((n) => n + 1);
    setView({ name: "report" });
    setSnap((current) => (current === "peek" ? "half" : current));
  };

  const dismissHint = () => {
    storeHintDismissed();
    setHintVisible(false);
  };

  const showReport = view.name === "report" && report !== null;
  const panelOpen = view.name !== "intro" || hintVisible;

  const panel = (() => {
    switch (view.name) {
      case "intro":
        return hintVisible ? <HintCard onDismiss={dismissHint} /> : null;
      case "parcel":
        return parcel ? (
          <ParcelCard
            parcel={parcel}
            crops={crops}
            crop={crop}
            date={date}
            onCropChange={setCrop}
            onDateChange={setDate}
            onSubmit={() => runReport(parcel, crop, date)}
            onClose={closePanel}
            onBackToReport={
              report
                ? () => {
                    setParcel(report.parcel);
                    setView({ name: "report" });
                  }
                : undefined
            }
          />
        ) : null;
      case "loading":
        return (
          <ProgressSteps
            parcelLabel={
              parcel
                ? `Działka ${parcel.number} · ${parcel.precinct}`
                : "Działka"
            }
            startedAt={view.startedAt}
            onCancel={cancel}
          />
        );
      case "error":
        return (
          <ErrorNotice
            message={view.message}
            onRetry={view.retry}
            onClose={closePanel}
          />
        );
      case "report":
        return report ? (
          <ReportPanel
            report={report}
            crops={crops}
            visibleLayers={visibleLayers}
            expandedActionId={expandedActionId}
            scrollRequest={scrollRequest}
            isDemo={isDemo}
            onExpandAction={setExpandedActionId}
            onShowAction={showAction}
            onShowFinding={showFinding}
            onShowPartner={showPartner}
            onToggleRisk={toggleRisk}
            onNewParcel={closePanel}
          />
        ) : null;
    }
  })();

  return (
    <div
      className="app"
      data-view={view.name}
      data-panel={panel ? "open" : "closed"}
    >
      <MapView
        ref={mapHandle}
        baseMap={baseMap}
        overlays={overlays}
        parcel={parcel}
        report={showReport ? report : null}
        visibleLayers={visibleLayers}
        highlight={highlight}
        focus={focus}
        selectedActionId={showReport ? expandedActionId : null}
        panelOpen={panelOpen}
        interactive={view.name !== "loading"}
        onMapClick={handleMapClick}
        onActionClick={handlePinClick}
        onZoomChange={setZoom}
      />

      <header className="topbar no-print">
        <SearchBar
          pending={lookupPending}
          error={searchError}
          onSearch={handleSearch}
          onClearError={() => setSearchError(null)}
        />
        {apiDown ? (
          <p className="status-banner" role="status">
            Serwer chwilowo nie odpowiada – raport może się nie wczytać.
          </p>
        ) : null}
        {isDemo ? (
          <p className="demo-badge">Tryb pokazowy: dane przykładowe</p>
        ) : null}
      </header>

      {panel ? (
        <Sheet
          snap={snap}
          onSnapChange={setSnap}
          label={showReport ? "Raport" : "Panel działki"}
        >
          <div
            className="panel-view"
            key={view.name}
            aria-live={view.name === "loading" ? "polite" : undefined}
          >
            {panel}
          </div>
        </Sheet>
      ) : null}

      <div className="map-tools no-print">
        <MapControls
          onZoomIn={() => mapHandle.current?.zoomIn()}
          onZoomOut={() => mapHandle.current?.zoomOut()}
          onLocate={() => mapHandle.current?.locate() ?? Promise.resolve()}
        />
        <LayersPopover
          baseMap={baseMap}
          onBaseMapChange={setBaseMap}
          overlays={overlays}
          onOverlaysChange={setOverlays}
          layers={showReport ? mapLayersOf(report) : []}
          visibleLayers={visibleLayers}
          onLayerToggle={(id, visible) => showLayers([id], visible)}
          zoom={zoom}
        />
      </div>
    </div>
  );
}
