import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  type Ref,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from "react";
import type {
  Action,
  Feature,
  Geometry,
  MapLayer,
  ParcelReport,
  ParcelSummary,
} from "../api/types";
import {
  type BaseMapId,
  CADASTRE_MIN_ZOOM,
  createBaseLayer,
  createCadastreLayer,
  createSoilLayer,
  type OverlayState,
  PHOTO_MIN_ZOOM,
} from "./baseLayers";
import { type CadastreStatus, monitorCadastre } from "./cadastreStatus";
import { anchorOf, extentOf } from "./geo";
import { layerColor } from "./layerColors";
import { MapOverview } from "./MapOverview";
import {
  createMainRiversLayer,
  createTopographyTiles,
  isTopographyLayer,
  TOPOGRAPHY_DETAIL_ZOOM,
  type TopographyId,
  topographyIdOf,
  topographyOptions,
} from "./topography";

type GeoJsonInput = Parameters<typeof L.geoJSON>[0];

export interface FocusRequest {
  /** Changes on every request, so repeating the same target flies again. */
  key: number;
  geometries: Geometry[];
  maxZoom?: number;
}

export interface MapHandle {
  zoomIn(): void;
  zoomOut(): void;
  locate(): Promise<void>;
  resetView(): void;
  focusMap(): void;
}

interface MapViewProps {
  ref?: Ref<MapHandle>;
  baseMap: BaseMapId;
  overlays: OverlayState;
  parcel: ParcelSummary | null;
  parcels: ParcelSummary[];
  report: ParcelReport | null;
  visibleLayers: Record<string, boolean>;
  highlight: Geometry | null;
  focus: FocusRequest | null;
  selectedActionId: string | null;
  panelOpen: boolean;
  overviewOpen: boolean;
  onCloseOverview: () => void;
  /** Restarts Pola's guided tour ("Jak to działa?" in the status bar). */
  onShowTour?: () => void;
  onMapClick: (lon: number, lat: number) => void;
  onActionClick: (actionId: string) => void;
  onZoomChange: (zoom: number) => void;
  onCadastreStatusChange?: (status: CadastreStatus) => void;
  topographyStatus: Partial<Record<TopographyId, CadastreStatus>>;
  onTopographyStatusChange: (id: TopographyId, status: CadastreStatus) => void;
}

function TopographyOverlay({
  map,
  selection,
  kind,
  oversized,
  notify,
}: {
  map: L.Map | null;
  selection: string;
  kind: "detail" | "overview" | "main-rivers";
  oversized: boolean;
  notify: MapViewProps["onTopographyStatusChange"];
}) {
  useEffect(() => {
    if (!map || !selection) return;
    const ids = selection.split(",").filter(isTopographyLayer);
    const update = (status: CadastreStatus) => {
      for (const id of ids) notify(id, status);
    };
    if (kind === "main-rivers") {
      const image = createMainRiversLayer();
      const loaded = () => update("available");
      const failed = () => update("error");
      image.on("load", loaded);
      image.on("error", failed);
      update("loading");
      image.addTo(map);
      return () => {
        image.off("load", loaded);
        image.off("error", failed);
        image.remove();
      };
    }
    const layer = createTopographyTiles(ids, kind, oversized);
    const stop = monitorCadastre(map, layer, update);
    layer.addTo(map);
    return () => {
      stop();
      layer.remove();
    };
  }, [map, selection, kind, oversized, notify]);

  return null;
}

/**
 * Report layers drawn on the map. The selected parcel is always outlined by the app
 * itself, so a report layer with the parcel outline would only duplicate it.
 */
export function mapLayersOf(report: ParcelReport): MapLayer[] {
  return report.layers.filter((layer) => layer.id !== "parcel");
}

const POLAND: L.LatLngBoundsExpression = [
  [49.0, 14.1],
  [54.9, 24.2],
];

const MOBILE_QUERY = "(max-width: 720px)";

function boundsOf(geometries: Geometry[]): L.LatLngBounds | null {
  const extent = extentOf(geometries);
  if (!extent) return null;
  return L.latLngBounds(
    [extent.south, extent.west],
    [extent.north, extent.east],
  );
}

/** Keeps fitted content clear of the floating panel (left sidebar or bottom sheet). */
function fitPadding(panelOpen: boolean): L.FitBoundsOptions {
  const mobile = window.matchMedia(MOBILE_QUERY).matches;
  if (!panelOpen)
    return { paddingTopLeft: [56, 65], paddingBottomRight: [56, 60] };
  if (mobile) {
    return {
      paddingTopLeft: [24, 88],
      paddingBottomRight: [56, Math.round(window.innerHeight * 0.62)],
    };
  }
  return { paddingTopLeft: [480, 74], paddingBottomRight: [80, 60] };
}

function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function escapeHtml(text: string): string {
  return text.replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        char
      ] ?? char,
  );
}

function tooltipFor(layer: MapLayer, feature: Feature | undefined): string {
  const name = feature?.properties?.name;
  const extra =
    typeof name === "string" && name ? ` · ${escapeHtml(name)}` : "";
  return `<strong>${escapeHtml(layer.title)}</strong>${extra}<br><span>${escapeHtml(layer.description)}</span>`;
}

const paneForGroup: Record<MapLayer["group"], string> = {
  context: "report-context",
  risk: "report-fill",
  retention: "report-fill",
  water: "report-fill",
};

// Flow lines carry a size class `cls` (0 = small rill … 3 = main channel): thicker and
// more opaque the more water they gather, so the main paths stand out from the mesh.
const FLOW_WEIGHT = [1, 2, 3.5, 5.5];
const FLOW_OPACITY = [0.35, 0.6, 0.85, 1];

export function lineSizeFor(
  properties: Record<string, unknown> | null | undefined,
  style: MapLayer["style"],
): { weight: number; opacity?: number } {
  const cls = properties?.cls;
  if (style.kind === "line" && typeof cls === "number") {
    const k = Math.max(0, Math.min(3, Math.round(cls)));
    return { weight: FLOW_WEIGHT[k] ?? 3, opacity: FLOW_OPACITY[k] ?? 1 };
  }
  return { weight: style.weight ?? (style.kind === "fill" ? 1 : 3) };
}

function createReportLayer(layer: MapLayer): L.GeoJSON {
  const { style } = layer;
  const color = layerColor(layer);
  const pane =
    style.kind === "fill" ? paneForGroup[layer.group] : "report-line";
  return L.geoJSON(layer.data as unknown as GeoJsonInput, {
    pane,
    style: (feature) => ({
      pane,
      color,
      opacity: style.kind === "fill" && style.weight === 0 ? 0 : 0.95,
      ...lineSizeFor(feature?.properties, style),
      fill: style.kind === "fill",
      fillColor: color,
      fillOpacity: style.fill_opacity ?? 0.35,
      dashArray: style.dash ?? undefined,
      lineCap: "round",
      lineJoin: "round",
    }),
    pointToLayer: (_feature, latlng) =>
      L.circleMarker(latlng, {
        pane: "report-line",
        radius: 6,
        color: "var(--color-surface)",
        weight: 2,
        fillColor: color,
        fillOpacity: 1,
      }),
    onEachFeature: (feature, leafletLayer) => {
      leafletLayer.bindTooltip(
        tooltipFor(layer, feature as unknown as Feature),
        { sticky: true, className: "map-tooltip", direction: "top" },
      );
    },
  });
}

function pinIcon(action: Action, selected: boolean): L.DivIcon {
  return L.divIcon({
    className: "pin-wrap",
    iconSize: [44, 44],
    iconAnchor: [22, 35],
    html: `<span class="pin pin-${action.kind}${selected ? " is-selected" : ""}">${escapeHtml(action.id)}</span>`,
  });
}

export function MapView({
  ref,
  baseMap,
  overlays,
  parcel,
  parcels,
  report,
  visibleLayers,
  highlight,
  focus,
  selectedActionId,
  panelOpen,
  overviewOpen,
  onCloseOverview,
  onShowTour,
  onMapClick,
  onActionClick,
  onZoomChange,
  onCadastreStatusChange,
  topographyStatus,
  onTopographyStatusChange,
}: MapViewProps) {
  const displayedParcels = useMemo(
    () => (report && parcel ? [parcel] : parcels),
    [report, parcel, parcels],
  );
  const containerRef = useRef<HTMLDivElement>(null);
  const attributionHost = useRef<HTMLDivElement>(null);
  const statusBar = useRef<HTMLElement>(null);

  useEffect(() => {
    const footer = statusBar.current;
    const app = footer?.parentElement;
    if (!footer || !app) return;
    const update = () => {
      app.style.setProperty("--status-height", `${footer.offsetHeight}px`);
    };
    const observer = new ResizeObserver(update);
    update();
    observer.observe(footer);
    return () => {
      observer.disconnect();
      app.style.removeProperty("--status-height");
    };
  }, []);
  const mapRef = useRef<L.Map | null>(null);
  const reportLayersRef = useRef(new Map<string, L.GeoJSON>());
  const callbacks = useRef({
    onMapClick,
    onActionClick,
    onZoomChange,
    onCadastreStatusChange,
  });
  callbacks.current = {
    onMapClick,
    onActionClick,
    onZoomChange,
    onCadastreStatusChange,
  };
  const panelOpenRef = useRef(panelOpen);
  panelOpenRef.current = panelOpen;
  const parcelRef = useRef(parcel);
  parcelRef.current = parcel;
  const [readyMap, setReadyMap] = useState<L.Map | null>(null);
  const [desktop, setDesktop] = useState(
    () => window.matchMedia("(min-width: 900px)").matches,
  );
  const [zoom, setZoom] = useState(6);

  useEffect(() => {
    const media = window.matchMedia("(min-width: 900px)");
    const updateDesktop = () => setDesktop(media.matches);
    media.addEventListener("change", updateDesktop);
    return () => media.removeEventListener("change", updateDesktop);
  }, []);
  const [scale, setScale] = useState<number | null>(null);
  const [position, setPosition] = useState<L.LatLng | null>(null);

  function resetView() {
    const map = mapRef.current;
    if (!map) return;
    const selected = parcelRef.current;
    if (!selected) {
      map.fitBounds(POLAND, { animate: !prefersReducedMotion() });
      return;
    }
    const bounds = boundsOf([selected.geometry]);
    if (!bounds) return;
    map.flyToBounds(bounds, {
      ...fitPadding(panelOpenRef.current),
      maxZoom: 18,
      animate: !prefersReducedMotion(),
    });
  }

  useImperativeHandle(ref, () => ({
    zoomIn: () => mapRef.current?.zoomIn(),
    zoomOut: () => mapRef.current?.zoomOut(),
    resetView,
    focusMap: () => containerRef.current?.focus({ preventScroll: true }),
    locate: () =>
      new Promise<void>((resolve, reject) => {
        const map = mapRef.current;
        if (!map || !("geolocation" in navigator)) {
          reject(new Error("Brak dostępu do lokalizacji."));
          return;
        }
        navigator.geolocation.getCurrentPosition(
          ({ coords }) => {
            const here = L.latLng(coords.latitude, coords.longitude);
            map.flyTo(here, 16, { animate: !prefersReducedMotion() });
            L.circleMarker(here, {
              radius: 7,
              color: "var(--color-surface)",
              weight: 3,
              fillColor: "var(--color-location)",
              fillOpacity: 1,
            }).addTo(map);
            resolve();
          },
          () => reject(new Error("Nie udało się ustalić lokalizacji.")),
          { enableHighAccuracy: true, timeout: 10000 },
        );
      }),
  }));

  // Map instance.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const map = L.map(container, {
      zoomControl: false,
      minZoom: 5,
      maxZoom: 20,
      zoomSnap: 0.5,
      worldCopyJump: false,
    });
    map.fitBounds(POLAND);
    map.attributionControl.setPrefix(false);
    // Keep Leaflet's dynamic provider credits in the status strip so tools and sheets cannot cover them.
    const attribution = map.attributionControl.getContainer();
    if (attribution) attributionHost.current?.append(attribution);
    for (const [name, zIndex] of [
      ["overlay-wms", 350],
      ["topography-wms", 375],
      ["report-context", 390],
      ["report-fill", 400],
      ["cadastre-wms", 410],
      ["report-line", 420],
      ["parcel", 440],
    ] as const) {
      map.createPane(name).style.zIndex = String(zIndex);
    }
    for (const name of ["overlay-wms", "topography-wms", "cadastre-wms"]) {
      const pane = map.getPane(name);
      if (pane) pane.style.pointerEvents = "none";
    }
    map.on("click", (event: L.LeafletMouseEvent) => {
      callbacks.current.onMapClick(event.latlng.lng, event.latlng.lat);
    });
    function updateScale() {
      const middle = map.getSize().divideBy(2);
      const distance = map.distance(
        map.containerPointToLatLng(middle),
        map.containerPointToLatLng(middle.add([96, 0])),
      );
      setScale(Math.round(distance / 0.0254));
      setZoom(map.getZoom());
    }
    map.on("moveend resize", updateScale);
    map.on("zoomend", () => callbacks.current.onZoomChange(map.getZoom()));
    map.on("mousemove", (event: L.LeafletMouseEvent) =>
      setPosition(event.latlng),
    );
    map.on("mouseout", () => setPosition(null));
    updateScale();
    callbacks.current.onZoomChange(map.getZoom());
    mapRef.current = map;
    setReadyMap(map);
    // The dashboard embeds the map in a card and the full report shows it on the whole screen:
    // Leaflet must learn about container size changes, not only window resizes.
    let frame = 0;
    const resize = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => map.invalidateSize({ pan: false }));
    });
    resize.observe(container);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Base map.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layer = createBaseLayer(baseMap).addTo(map);
    return () => {
      layer.remove();
    };
  }, [baseMap]);

  // WMS overlays.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !overlays.soil) return;
    const layer = createSoilLayer();
    layer.options.pane = "overlay-wms";
    layer.addTo(map);
    return () => {
      layer.remove();
    };
  }, [overlays.soil]);

  const cadastreInRange = zoom >= CADASTRE_MIN_ZOOM;
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const notify = (status: CadastreStatus) =>
      callbacks.current.onCadastreStatusChange?.(status);
    if (!overlays.cadastre || !cadastreInRange) {
      notify(overlays.cadastre ? "zoom" : "off");
      return;
    }

    const layer = createCadastreLayer();
    const stopMonitoring = monitorCadastre(map, layer, notify);
    layer.addTo(map);
    return () => {
      stopMonitoring();
      layer.remove();
    };
  }, [overlays.cadastre, cadastreInRange]);

  const detailedTopography = zoom >= TOPOGRAPHY_DETAIL_ZOOM;
  const activeTopography = useMemo(() => {
    const active = new Set<TopographyId>();
    for (const { id } of topographyOptions) {
      if (overlays.topography[id]) active.add(id);
    }
    for (const { id } of report?.layers ?? []) {
      const topographyId = topographyIdOf(id);
      if (topographyId && visibleLayers[id]) active.add(topographyId);
    }
    return topographyOptions.map(({ id }) => id).filter((id) => active.has(id));
  }, [overlays.topography, report, visibleLayers]);

  // Report layers also supply local context when the public WMS is unavailable.
  useEffect(() => {
    const built = new Map<string, L.GeoJSON>();
    for (const layer of report ? mapLayersOf(report) : []) {
      built.set(layer.id, createReportLayer(layer));
    }
    reportLayersRef.current = built;
    return () => {
      for (const layer of built.values()) layer.remove();
      reportLayersRef.current = new Map();
    };
  }, [report]);

  // `report` is a dependency on purpose: layers are rebuilt per report and must be re-added.
  // biome-ignore lint/correctness/useExhaustiveDependencies: see above.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    for (const [id, layer] of reportLayersRef.current) {
      const topographyId = topographyIdOf(id);
      const status = topographyId ? topographyStatus[topographyId] : undefined;
      const show = topographyId
        ? detailedTopography &&
          activeTopography.includes(topographyId) &&
          (status === "error" || status === "empty")
        : visibleLayers[id];
      if (show) layer.addTo(map);
      else layer.remove();
    }
  }, [
    visibleLayers,
    report,
    detailedTopography,
    activeTopography,
    topographyStatus,
  ]);

  // Selected parcel outline.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layers = displayedParcels.flatMap((selected) => {
      const halo = L.geoJSON(selected.geometry as unknown as GeoJsonInput, {
        pane: "parcel",
        interactive: false,
        style: { color: "var(--color-parcel-casing)", weight: 6, fill: false },
      }).addTo(map);
      const outline = L.geoJSON(selected.geometry as unknown as GeoJsonInput, {
        pane: "parcel",
        interactive: false,
        style: {
          color: "var(--color-parcel-stroke)",
          weight: 2.5,
          fillColor: "var(--color-parcel-fill)",
          fillOpacity: 1,
        },
      }).addTo(map);
      outline.bindTooltip(escapeHtml(selected.number), {
        permanent: true,
        direction: "center",
        className: "parcel-label",
      });
      return [halo, outline];
    });
    return () => {
      layers.forEach((layer) => {
        layer.remove();
      });
    };
  }, [displayedParcels]);

  // Fly to a newly selected parcel (before the report exists).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !displayedParcels.length || report) return;
    const bounds = boundsOf(displayedParcels.map((item) => item.geometry));
    if (!bounds) return;
    map.flyToBounds(bounds, {
      ...fitPadding(panelOpenRef.current),
      maxZoom: 17,
      animate: !prefersReducedMotion(),
      duration: 0.8,
    });
  }, [displayedParcels, report]);

  // Fit to the parcel and all suggested places once the report arrives.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !report) return;
    const geometries = [
      report.parcel.geometry,
      ...report.actions.flatMap((action) =>
        action.location ? [action.location] : [],
      ),
    ];
    const bounds = boundsOf(geometries);
    if (!bounds) return;
    map.flyToBounds(bounds.pad(0.08), {
      ...fitPadding(panelOpenRef.current),
      maxZoom: 18,
      animate: !prefersReducedMotion(),
      duration: 0.9,
    });
  }, [report]);

  // Numbered pins for actions.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !report) return;
    const markers = report.actions.flatMap((action) => {
      const anchor = action.location ? anchorOf(action.location) : null;
      if (!anchor) return [];
      const marker = L.marker([anchor[1], anchor[0]], {
        icon: pinIcon(action, action.id === selectedActionId),
        title: `${action.id}: ${action.title}`,
        alt: `${action.id}: ${action.title}`,
        keyboard: true,
        bubblingMouseEvents: false,
        riseOnHover: true,
        zIndexOffset: action.id === selectedActionId ? 1000 : -action.priority,
      });
      marker.on("click", () => callbacks.current.onActionClick(action.id));
      marker.on("keypress", (event: L.LeafletKeyboardEvent) => {
        if (event.originalEvent.key === "Enter") {
          callbacks.current.onActionClick(action.id);
        }
      });
      return [marker.addTo(map)];
    });
    return () => {
      for (const marker of markers) marker.remove();
    };
  }, [report, selectedActionId]);

  // Temporary highlight, e.g. a partner's parcel.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !highlight) return;
    const layer = L.geoJSON(highlight as unknown as GeoJsonInput, {
      pane: "parcel",
      interactive: false,
      style: {
        color: "var(--color-map-highlight)",
        weight: 4,
        fillColor: "var(--color-map-highlight)",
        fillOpacity: 0.18,
      },
      pointToLayer: (_feature, latlng) =>
        L.circleMarker(latlng, {
          radius: 14,
          color: "var(--color-map-highlight)",
          weight: 4,
        }),
    }).addTo(map);
    return () => {
      layer.remove();
    };
  }, [highlight]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focus) return;
    const bounds = boundsOf(focus.geometries);
    if (!bounds) return;
    map.flyToBounds(bounds.pad(0.15), {
      ...fitPadding(panelOpenRef.current),
      maxZoom: focus.maxZoom ?? 18,
      animate: !prefersReducedMotion(),
      duration: 0.7,
    });
  }, [focus]);

  const baseSource =
    baseMap === "relief"
      ? "Rzeźba terenu GUGiK / OpenTopoMap"
      : baseMap === "photo" && zoom >= PHOTO_MIN_ZOOM
        ? "Ortofotomapa GUGiK"
        : "OpenStreetMap";

  return (
    <>
      <div
        ref={containerRef}
        className="map"
        role="application"
        aria-label="Mapa. Strzałki przesuwają widok, plus i minus zmieniają skalę, Enter wybiera działkę w środku, zero przywraca widok."
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          const map = mapRef.current;
          if (event.key === "Enter" && map) {
            const center = map.getCenter();
            onMapClick(center.lng, center.lat);
          } else if (event.key === "0") {
            resetView();
          }
        }}
      />
      <TopographyOverlay
        map={readyMap}
        selection={detailedTopography ? activeTopography.join(",") : ""}
        kind="detail"
        oversized={zoom < 15}
        notify={onTopographyStatusChange}
      />
      <TopographyOverlay
        map={readyMap}
        selection={
          !detailedTopography && activeTopography.includes("roads")
            ? "roads"
            : ""
        }
        kind="overview"
        oversized={zoom < 8}
        notify={onTopographyStatusChange}
      />
      <TopographyOverlay
        map={readyMap}
        selection={
          !detailedTopography && activeTopography.includes("watercourses")
            ? "watercourses"
            : ""
        }
        kind="main-rivers"
        oversized={false}
        notify={onTopographyStatusChange}
      />
      {desktop && overviewOpen && readyMap ? (
        <MapOverview
          mainMap={readyMap}
          parcels={displayedParcels}
          onClose={onCloseOverview}
        />
      ) : null}
      <footer ref={statusBar} className="map-status no-print">
        <span>
          Skala{" "}
          <b>{scale === null ? "–" : `1:${scale.toLocaleString("pl-PL")}`}</b>
        </span>
        {position ? (
          <span className="status-coordinates">
            WGS84{" "}
            <b>
              {position.lat.toFixed(5)}°, {position.lng.toFixed(5)}°
            </b>
          </span>
        ) : null}
        {onShowTour ? (
          <button type="button" className="status-help" onClick={onShowTour}>
            Jak to działa?
          </button>
        ) : null}
        <span className="status-credit">
          <b>Prototyp konkursowy · HackNation 2026</b>
          <span> · {baseSource}</span>
        </span>
        <div ref={attributionHost} className="map-attribution" />
      </footer>
    </>
  );
}
