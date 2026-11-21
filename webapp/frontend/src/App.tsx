import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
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
  ReportPending,
  Risk,
  TerrainMode,
} from "./api/types";
import { cropFallbackLabels, isoDay } from "./lib/format";
import type { BaseMapId, OverlayState } from "./map/baseLayers";
import type { CadastreStatus } from "./map/cadastreStatus";
import {
  type FocusRequest,
  type MapHandle,
  MapView,
  mapLayersOf,
} from "./map/MapView";
import type { TopographyId } from "./map/topography";
import { ErrorNotice, WaitingNotice } from "./panel/Notices";
import { ParcelCard } from "./panel/ParcelCard";
import { ProgressSteps } from "./panel/ProgressSteps";
import { ReportPanel } from "./report/ReportPanel";
import { BaseMapPicker } from "./ui/BaseMapPicker";
import { LayersIcon, MapPinIcon } from "./ui/icons";
import { LayersPanel } from "./ui/LayersPanel";
import { MapControls } from "./ui/MapControls";
import { LookupNotice, SearchBar } from "./ui/SearchBar";
import { Sheet, type SheetSnap } from "./ui/Sheet";

type View =
  | { name: "intro" }
  | { name: "parcel" }
  | { name: "loading"; startedAt: number }
  | { name: "report" }
  | {
      name: "waiting";
      pending: ReportPending;
      polling: boolean;
      request: ReportRequest;
    }
  | { name: "error"; message: string; retry?: () => void };

interface ReportRequest {
  parcel: ParcelSummary;
  crop: CropCode;
  day: string;
  terrainMode: TerrainMode;
}

const DEFAULT_CROP: CropCode = "winter_wheat";
/** Give up on a report after this long and offer a retry. */
const REPORT_TIMEOUT_MS = 45_000;
const LOOKUP_TIMEOUT_MS = 12_000;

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
  const lookupRef = useRef<AbortController | null>(null);

  const [view, setView] = useState<View>({ name: "intro" });
  const [overviewOpen, setOverviewOpen] = useState(true);
  const [panelCollapsed, setPanelCollapsed] = useState(false);
  const [layersOpen, setLayersOpen] = useState(false);
  const layersPanelId = useId();
  const layersButton = useRef<HTMLButtonElement>(null);
  const panelButton = useRef<HTMLButtonElement>(null);
  const overviewButton = useRef<HTMLButtonElement>(null);
  const panelView = useRef<HTMLDivElement>(null);
  const [crops, setCrops] = useState<Crop[]>(fallbackCrops);
  const [crop, setCrop] = useState<CropCode>(DEFAULT_CROP);
  const [date, setDate] = useState(() => isoDay(new Date()));
  const [dateOptionsOpen, setDateOptionsOpen] = useState(false);
  const [terrainMode, setTerrainMode] = useState<TerrainMode>("overview");
  const [parcel, setParcel] = useState<ParcelSummary | null>(null);
  const [report, setReport] = useState<ParcelReport | null>(null);
  const [lookupPending, setLookupPending] = useState(false);
  const [searchError, setSearchError] = useState<{
    message: string;
    retry?: () => void;
  } | null>(null);
  const [apiDown, setApiDown] = useState(false);

  const [baseMap, setBaseMap] = useState<BaseMapId>("map");
  const [overlays, setOverlays] = useState<OverlayState>({
    cadastre: true,
    soil: false,
    topography: {},
  });
  const [zoom, setZoom] = useState(6);
  const [cadastreStatus, setCadastreStatus] = useState<CadastreStatus>("zoom");
  const [topographyStatus, setTopographyStatus] = useState<
    Partial<Record<TopographyId, CadastreStatus>>
  >({});
  const handleTopographyStatus = useCallback(
    (id: TopographyId, status: CadastreStatus) => {
      setTopographyStatus((previous) =>
        previous[id] === status ? previous : { ...previous, [id]: status },
      );
    },
    [],
  );
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>(
    {},
  );
  const [focus, setFocus] = useState<FocusRequest | null>(null);
  const [highlight, setHighlight] = useState<Geometry | null>(null);
  const [expandedActionId, setExpandedActionId] = useState<string | null>(null);
  const [scrollRequest, setScrollRequest] = useState(0);
  const [snap, setSnap] = useState<SheetSnap>("half");

  useEffect(() => {
    if (view.name !== "intro" && !panelCollapsed) {
      panelView.current?.focus({ preventScroll: true });
    }
  }, [panelCollapsed, view.name]);

  useEffect(
    () => () => {
      requestRef.current?.abort();
      lookupRef.current?.abort();
    },
    [],
  );

  // Crops and a quiet health check.
  useEffect(() => {
    const controller = new AbortController();
    let healthRetry: number | undefined;
    api
      .crops(controller.signal)
      .then((list) => {
        if (list.length > 0) setCrops(list);
      })
      .catch(() => undefined);
    async function probeHealth() {
      const healthy = await isApiHealthy(
        window.location.origin,
        controller.signal,
      ).catch(() => false);
      if (controller.signal.aborted) return;
      setApiDown(!healthy);
      if (!healthy) healthRetry = window.setTimeout(probeHealth, 2000);
    }
    if (!isDemo) void probeHealth();
    return () => {
      window.clearTimeout(healthRetry);
      controller.abort();
    };
  }, [api, isDemo]);

  const startRequest = () => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    return controller;
  };

  const selectParcel = useCallback(
    (found: ParcelSummary) => {
      const sameParcel = parcel?.id === found.id;
      if (!sameParcel) {
        requestRef.current?.abort();
        requestRef.current = null;
        setReport(null);
        setVisibleLayers({});
        setExpandedActionId(null);
        setHighlight(null);
        setFocus(null);
        setDateOptionsOpen(false);
        setView({ name: "parcel" });
        setSnap("half");
      }
      setParcel(found);
      setSearchError(null);
      setPanelCollapsed(false);
      setLayersOpen(false);
    },
    [parcel?.id],
  );

  const lookUp = (
    load: (signal: AbortSignal) => Promise<ParcelSummary>,
    origin: "map" | "search",
  ) => {
    lookupRef.current?.abort();
    const controller = new AbortController();
    lookupRef.current = controller;
    setLookupPending(true);
    setSearchError(null);
    let timedOut = false;
    const deadline = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, LOOKUP_TIMEOUT_MS);
    load(controller.signal)
      .then((found) => {
        if (!controller.signal.aborted) selectParcel(found);
      })
      .catch((error: unknown) => {
        if (
          lookupRef.current !== controller ||
          (isAbort(error, controller.signal) && !timedOut)
        )
          return;
        const retry =
          timedOut ||
          !(error instanceof ApiRequestError) ||
          error.kind === "network" ||
          error.kind === "unavailable";
        const detail = timedOut
          ? "Źródło danych o działkach długo nie odpowiada."
          : errorMessage(error, "Nie udało się wyszukać działki.");
        setSearchError({
          message:
            origin === "map"
              ? `Nie udało się sprawdzić ostatniego kliknięcia. ${detail}`
              : detail,
          ...(retry ? { retry: () => lookUp(load, origin) } : {}),
        });
      })
      .finally(() => {
        window.clearTimeout(deadline);
        if (lookupRef.current === controller) setLookupPending(false);
      });
  };

  const handleMapClick = (lon: number, lat: number) => {
    lookUp((signal) => api.parcelAt(lon, lat, signal), "map");
  };

  const handleSearch = (query: string) =>
    lookUp((signal) => api.searchParcel(query, signal), "search");

  function applyReport(result: ParcelReport) {
    setReport(result);
    setParcel(result.parcel);
    setVisibleLayers((current) =>
      Object.fromEntries(
        result.layers.map((layer) => [
          layer.id,
          current[layer.id] ?? layer.visible,
        ]),
      ),
    );
    const first = [...result.actions].sort(
      (a, b) => a.priority - b.priority,
    )[0];
    setExpandedActionId(first?.id ?? null);
    setHighlight(null);
  }

  function runReport(request: ReportRequest, keepWaiting = false) {
    const controller = startRequest();
    const { parcel: target, crop: cropCode, day, terrainMode } = request;
    let shownPartial = keepWaiting && report !== null;
    let pollTimer: number | undefined;

    if (!keepWaiting) {
      lookupRef.current?.abort();
      lookupRef.current = null;
      setReport(null);
      setVisibleLayers({});
      setExpandedActionId(null);
      setLookupPending(false);
      setView({ name: "loading", startedAt: Date.now() });
      setSnap("half");
    } else {
      setView((current) =>
        current.name === "waiting" ? { ...current, polling: true } : current,
      );
    }

    controller.signal.addEventListener(
      "abort",
      () => window.clearTimeout(pollTimer),
      { once: true },
    );

    async function receive() {
      let timedOut = false;
      const deadline = window.setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, REPORT_TIMEOUT_MS);
      try {
        const result = await api.report(
          {
            parcelId: target.id,
            crop: cropCode,
            date: day,
            terrainMode,
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;

        if ("status" in result) {
          if (result.partial_report && !shownPartial) {
            applyReport(result.partial_report);
            shownPartial = true;
          }
          setView({
            name: "waiting",
            pending: result,
            polling: keepWaiting,
            request,
          });
          if (keepWaiting) {
            const delay = Math.max(1, result.retry_after_seconds) * 1000;
            pollTimer = window.setTimeout(receive, delay);
          }
        } else {
          applyReport(result);
          setView({ name: "report" });
        }
      } catch (error) {
        if (
          requestRef.current !== controller ||
          (isAbort(error, controller.signal) && !timedOut)
        )
          return;
        setView({
          name: "error",
          message: timedOut
            ? "Serwer długo nie odpowiada. Możesz spróbować ponownie."
            : errorMessage(error, "Nie udało się przygotować raportu."),
          retry: () => runReport(request),
        });
      } finally {
        window.clearTimeout(deadline);
      }
    }
    void receive();
  }

  const cancel = () => {
    requestRef.current?.abort();
    requestRef.current = null;
    setView(parcel ? { name: "parcel" } : { name: "intro" });
  };

  const closePanel = useCallback(() => {
    requestRef.current?.abort();
    requestRef.current = null;
    lookupRef.current?.abort();
    lookupRef.current = null;
    setLookupPending(false);
    setParcel(null);
    setReport(null);
    setHighlight(null);
    setVisibleLayers({});
    setView({ name: "intro" });
    mapHandle.current?.focusMap();
  }, []);

  useEffect(() => {
    if (layersOpen || panelCollapsed || view.name === "intro") return;
    const panel = panelView.current;
    if (!panel) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setPanelCollapsed(true);
      panelButton.current?.focus();
    };
    panel.addEventListener("keydown", closeOnEscape);
    return () => panel.removeEventListener("keydown", closeOnEscape);
  }, [layersOpen, panelCollapsed, view.name]);

  const closeLayers = useCallback(() => {
    setLayersOpen(false);
    layersButton.current?.focus({ preventScroll: true });
  }, []);

  const openAnalysisPanel = () => {
    if (view.name === "parcel") setDateOptionsOpen(true);
    setLayersOpen(false);
    setPanelCollapsed(false);
    setSnap((current) => (current === "peek" ? "half" : current));
    window.requestAnimationFrame(() =>
      panelView.current?.focus({ preventScroll: true }),
    );
  };

  useEffect(() => {
    if (!layersOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) closeLayers();
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [closeLayers, layersOpen]);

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
    setPanelCollapsed(false);
    setLayersOpen(false);
    setSnap((current) => (current === "peek" ? "half" : current));
  };

  const showReport =
    (view.name === "report" || view.name === "waiting") && report !== null;
  const panelOpen = view.name !== "intro" && !panelCollapsed;
  const sheetOpen = panelOpen || layersOpen;

  const reportPanel = report ? (
    <ReportPanel
      report={report}
      crops={crops}
      visibleLayers={visibleLayers}
      expandedActionId={expandedActionId}
      scrollRequest={scrollRequest}
      isDemo={isDemo}
      isPartial={view.name === "waiting"}
      onExpandAction={setExpandedActionId}
      onShowAction={showAction}
      onShowFinding={showFinding}
      onShowPartner={showPartner}
      onToggleRisk={toggleRisk}
      onNewParcel={closePanel}
    />
  ) : null;

  const panel = (() => {
    switch (view.name) {
      case "intro":
        return null;
      case "parcel":
        return parcel ? (
          <ParcelCard
            parcel={parcel}
            crops={crops}
            crop={crop}
            date={date}
            dateOptionsOpen={dateOptionsOpen}
            terrainMode={terrainMode}
            onTerrainModeChange={setTerrainMode}
            onDateOptionsChange={setDateOptionsOpen}
            onCropChange={setCrop}
            onDateChange={setDate}
            onSubmit={() => runReport({ parcel, crop, day: date, terrainMode })}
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
      case "waiting":
        return (
          <>
            <WaitingNotice
              parcelLabel={`Działka ${view.request.parcel.number} · ${view.request.parcel.precinct}`}
              message={view.pending.message}
              hasPartial={report !== null}
              polling={view.polling}
              onWait={() => runReport(view.request, true)}
              onCancel={cancel}
            />
            {reportPanel}
          </>
        );
      case "report":
        return reportPanel;
    }
  })();

  return (
    <div
      className="app"
      data-view={view.name}
      data-panel={sheetOpen ? "open" : "closed"}
    >
      <h1 className="visually-hidden">Woda na polu</h1>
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
        panelOpen={sheetOpen}
        overviewOpen={overviewOpen}
        onCloseOverview={() => {
          setOverviewOpen(false);
          overviewButton.current?.focus();
        }}
        onMapClick={handleMapClick}
        onActionClick={handlePinClick}
        onZoomChange={setZoom}
        onCadastreStatusChange={setCadastreStatus}
        topographyStatus={topographyStatus}
        onTopographyStatusChange={handleTopographyStatus}
      />

      <header className="topbar no-print">
        <SearchBar
          pending={lookupPending}
          error={sheetOpen ? null : (searchError?.message ?? null)}
          onRetry={searchError?.retry}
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

      <BaseMapPicker value={baseMap} onChange={setBaseMap} />

      <nav className="tool-rail no-print" aria-label="Narzędzia mapy">
        <button
          type="button"
          ref={layersButton}
          className="tool-button layers-button"
          aria-label="Warstwy mapy"
          aria-expanded={layersOpen}
          aria-controls={layersOpen ? layersPanelId : undefined}
          title="Warstwy mapy"
          onClick={() => {
            if (layersOpen) closeLayers();
            else setLayersOpen(true);
          }}
        >
          <LayersIcon />
        </button>
        <button
          type="button"
          ref={overviewButton}
          className="tool-button desktop-tool"
          aria-label="Mapa przeglądowa"
          aria-pressed={overviewOpen}
          title="Mapa przeglądowa"
          onClick={() => setOverviewOpen((open) => !open)}
        >
          <LayersIcon />
        </button>
        {view.name !== "intro" ? (
          <button
            type="button"
            ref={panelButton}
            className="tool-button"
            aria-label={showReport ? "Panel raportu" : "Panel działki"}
            aria-expanded={panelOpen && !layersOpen}
            title={showReport ? "Panel raportu" : "Panel działki"}
            onClick={() => {
              if (layersOpen) {
                setLayersOpen(false);
                setPanelCollapsed(false);
              } else {
                setPanelCollapsed((collapsed) => !collapsed);
              }
            }}
          >
            <MapPinIcon />
          </button>
        ) : null}
      </nav>

      {sheetOpen ? (
        <Sheet
          snap={snap}
          onSnapChange={setSnap}
          label={
            layersOpen
              ? "Warstwy mapy"
              : showReport
                ? "Raport"
                : "Panel działki"
          }
          kind={layersOpen ? "layers" : "work"}
          notice={
            searchError ? (
              <LookupNotice
                message={searchError.message}
                retry={searchError.retry}
                dismiss={() => setSearchError(null)}
              />
            ) : null
          }
        >
          {panel && panelOpen ? (
            <div className="sheet-pane" hidden={layersOpen}>
              <div
                ref={panelView}
                className="panel-view"
                tabIndex={-1}
                key={view.name}
                aria-live={view.name === "loading" ? "polite" : undefined}
              >
                {panel}
              </div>
            </div>
          ) : null}
          {layersOpen ? (
            <LayersPanel
              panelId={layersPanelId}
              onClose={closeLayers}
              overlays={overlays}
              onOverlaysChange={setOverlays}
              layers={showReport ? mapLayersOf(report) : []}
              visibleLayers={visibleLayers}
              onLayerToggle={(id, visible) => showLayers([id], visible)}
              zoom={zoom}
              cadastreStatus={cadastreStatus}
              parcelNumber={parcel?.number}
              analysis={
                view.name === "parcel"
                  ? "settings"
                  : view.name === "loading" || view.name === "waiting"
                    ? "working"
                    : view.name === "error"
                      ? "error"
                      : null
              }
              onOpenAnalysis={openAnalysisPanel}
              topographyStatus={topographyStatus}
            />
          ) : null}
        </Sheet>
      ) : null}

      <div className="map-tools no-print">
        <MapControls
          onZoomIn={() => mapHandle.current?.zoomIn()}
          onZoomOut={() => mapHandle.current?.zoomOut()}
          onLocate={() => mapHandle.current?.locate() ?? Promise.resolve()}
          onReset={() => mapHandle.current?.resetView()}
          parcelSelected={parcel !== null}
        />
      </div>
    </div>
  );
}
