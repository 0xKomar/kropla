import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { type Ref, useEffect, useImperativeHandle, useRef } from "react";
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
  createBaseLayer,
  createCadastreLayer,
  createSoilLayer,
  type OverlayState,
} from "./baseLayers";
import { anchorOf, extentOf } from "./geo";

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
}

interface MapViewProps {
  ref?: Ref<MapHandle>;
  baseMap: BaseMapId;
  overlays: OverlayState;
  parcel: ParcelSummary | null;
  report: ParcelReport | null;
  visibleLayers: Record<string, boolean>;
  highlight: Geometry | null;
  focus: FocusRequest | null;
  selectedActionId: string | null;
  panelOpen: boolean;
  interactive: boolean;
  onMapClick: (lon: number, lat: number) => void;
  onActionClick: (actionId: string) => void;
  onZoomChange: (zoom: number) => void;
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

const toLeaflet = (geometry: Geometry) =>
  L.geoJSON(geometry as unknown as GeoJsonInput);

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
  if (!panelOpen) return { padding: [64, 64] };
  if (mobile) {
    return {
      paddingTopLeft: [24, 88],
      paddingBottomRight: [24, Math.round(window.innerHeight * 0.6)],
    };
  }
  return { paddingTopLeft: [452, 96], paddingBottomRight: [80, 48] };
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
  const pane =
    style.kind === "fill" ? paneForGroup[layer.group] : "report-line";
  return L.geoJSON(layer.data as unknown as GeoJsonInput, {
    pane,
    style: (feature) => ({
      pane,
      color: style.color,
      opacity: style.kind === "fill" && style.weight === 0 ? 0 : 0.95,
      ...lineSizeFor(feature?.properties, style),
      fill: style.kind === "fill",
      fillColor: style.color,
      fillOpacity: style.fill_opacity ?? 0.35,
      dashArray: style.dash ?? undefined,
      lineCap: "round",
      lineJoin: "round",
    }),
    pointToLayer: (_feature, latlng) =>
      L.circleMarker(latlng, {
        pane: "report-line",
        radius: 6,
        color: "#fff",
        weight: 2,
        fillColor: style.color,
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
    iconSize: [36, 36],
    iconAnchor: [18, 18],
    html: `<span class="pin pin-${action.kind}${selected ? " is-selected" : ""}">${escapeHtml(action.id)}</span>`,
  });
}

export function MapView({
  ref,
  baseMap,
  overlays,
  parcel,
  report,
  visibleLayers,
  highlight,
  focus,
  selectedActionId,
  panelOpen,
  interactive,
  onMapClick,
  onActionClick,
  onZoomChange,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const reportLayersRef = useRef(new Map<string, L.GeoJSON>());
  const callbacks = useRef({ onMapClick, onActionClick, onZoomChange });
  callbacks.current = { onMapClick, onActionClick, onZoomChange };
  const interactiveRef = useRef(interactive);
  interactiveRef.current = interactive;
  const panelOpenRef = useRef(panelOpen);
  panelOpenRef.current = panelOpen;

  useImperativeHandle(ref, () => ({
    zoomIn: () => mapRef.current?.zoomIn(),
    zoomOut: () => mapRef.current?.zoomOut(),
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
              color: "#fff",
              weight: 3,
              fillColor: "#0a84ff",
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
    for (const [name, zIndex] of [
      ["overlay-wms", 350],
      ["report-context", 390],
      ["report-fill", 400],
      ["report-line", 420],
      ["parcel", 440],
    ] as const) {
      map.createPane(name).style.zIndex = String(zIndex);
    }
    const pane = map.getPane("overlay-wms");
    if (pane) pane.style.pointerEvents = "none";
    map.on("click", (event: L.LeafletMouseEvent) => {
      if (!interactiveRef.current) return;
      callbacks.current.onMapClick(event.latlng.lng, event.latlng.lat);
    });
    map.on("zoomend", () => callbacks.current.onZoomChange(map.getZoom()));
    callbacks.current.onZoomChange(map.getZoom());
    mapRef.current = map;
    return () => {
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

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !overlays.cadastre) return;
    const layer = createCadastreLayer();
    layer.options.pane = "overlay-wms";
    layer.addTo(map);
    return () => {
      layer.remove();
    };
  }, [overlays.cadastre]);

  // Report layers: rebuilt per report, shown according to visibleLayers.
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
      if (visibleLayers[id]) layer.addTo(map);
      else layer.remove();
    }
  }, [visibleLayers, report]);

  // Selected parcel outline.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !parcel) return;
    const halo = L.geoJSON(parcel.geometry as unknown as GeoJsonInput, {
      pane: "parcel",
      interactive: false,
      style: { color: "#ffffff", weight: 7, opacity: 0.85, fill: false },
    }).addTo(map);
    const outline = L.geoJSON(parcel.geometry as unknown as GeoJsonInput, {
      pane: "parcel",
      interactive: false,
      style: {
        color: "#0a84ff",
        weight: 3,
        fillColor: "#0a84ff",
        fillOpacity: report ? 0.04 : 0.14,
      },
    }).addTo(map);
    return () => {
      halo.remove();
      outline.remove();
    };
  }, [parcel, report]);

  // Fly to a newly selected parcel (before the report exists).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !parcel || report) return;
    const bounds = toLeaflet(parcel.geometry).getBounds();
    map.flyToBounds(bounds, {
      ...fitPadding(panelOpenRef.current),
      maxZoom: 17,
      animate: !prefersReducedMotion(),
      duration: 0.8,
    });
  }, [parcel, report]);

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
        color: "#ff9f0a",
        weight: 4,
        fillColor: "#ff9f0a",
        fillOpacity: 0.18,
      },
      pointToLayer: (_feature, latlng) =>
        L.circleMarker(latlng, { radius: 14, color: "#ff9f0a", weight: 4 }),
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

  return (
    <div
      ref={containerRef}
      className="map"
      role="application"
      aria-label="Mapa. Kliknij działkę, aby ją wybrać."
    />
  );
}
