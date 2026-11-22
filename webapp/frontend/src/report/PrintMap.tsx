import { useState } from "react";
import type { Geometry, ParcelReport } from "../api/types";
import { anchorOf, extentOf, type LonLat } from "../map/geo";
import { layerColor } from "../map/layerColors";

interface PrintMapProps {
  priorityId: string | undefined;
  report: ParcelReport;
  visibleLayers: Record<string, boolean>;
}

const WIDTH = 680;
const HEIGHT = 400;
const METERS_PER_DEGREE = 111_320;

type Project = (position: LonLat) => [number, number];

function ringPath(ring: unknown, project: Project, close: boolean): string {
  if (!Array.isArray(ring)) return "";
  const points = ring.filter(
    (p): p is LonLat => Array.isArray(p) && typeof p[0] === "number",
  );
  return (
    points
      .map((p, i) => {
        const [x, y] = project(p);
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join("") + (close ? "Z" : "")
  );
}

function geometryPath(geometry: Geometry, project: Project): string {
  const c = geometry.coordinates as unknown[];
  switch (geometry.type) {
    case "LineString":
      return ringPath(c, project, false);
    case "MultiLineString":
      return c.map((line) => ringPath(line, project, false)).join("");
    case "Polygon":
      return c.map((ring) => ringPath(ring, project, true)).join("");
    case "MultiPolygon":
      return c
        .map((polygon) =>
          Array.isArray(polygon)
            ? polygon.map((ring) => ringPath(ring, project, true)).join("")
            : "",
        )
        .join("");
    default:
      return "";
  }
}

/** Orthophoto and report geometry share a geographic bounding box. */
export function PrintMap({ report, visibleLayers, priorityId }: PrintMapProps) {
  const [failedPhoto, setFailedPhoto] = useState<string | null>(null);
  const actions = report.actions.filter((action) => action.id === priorityId);
  const focus = [
    report.parcel.geometry,
    ...actions.flatMap((a) => (a.location ? [a.location] : [])),
  ];
  const extent = extentOf(focus);
  if (!extent) return null;
  const midLat = ((extent.south + extent.north) / 2) * (Math.PI / 180);
  const kx = Math.cos(midLat);
  const spanX = Math.max((extent.east - extent.west) * kx, 1e-5);
  const spanY = Math.max(extent.north - extent.south, 1e-5);
  const scale = Math.min(WIDTH / (spanX * 1.45), HEIGHT / (spanY * 1.45));
  const cx = ((extent.west + extent.east) / 2) * kx;
  const cy = (extent.south + extent.north) / 2;
  const bounds = [
    (cx - WIDTH / (2 * scale)) / kx,
    cy - HEIGHT / (2 * scale),
    (cx + WIDTH / (2 * scale)) / kx,
    cy + HEIGHT / (2 * scale),
  ];
  const params = new URLSearchParams({
    SERVICE: "WMS",
    VERSION: "1.1.1",
    REQUEST: "GetMap",
    LAYERS: "Raster",
    STYLES: "",
    SRS: "EPSG:4326",
    BBOX: bounds.join(","),
    WIDTH: String(WIDTH * 2),
    HEIGHT: String(HEIGHT * 2),
    FORMAT: "image/jpeg",
  });
  const photoUrl = `https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution?${params}`;
  const project: Project = ([lon, lat]) => [
    WIDTH / 2 + (lon * kx - cx) * scale,
    HEIGHT / 2 - (lat - cy) * scale,
  ];

  const scaleMeters = (() => {
    const metersPerPx = METERS_PER_DEGREE / scale;
    const target = metersPerPx * 120;
    const steps = [10, 20, 50, 100, 200, 500, 1000, 2000];
    return steps.find((s) => s >= target * 0.6) ?? 2000;
  })();
  const scalePx = (scaleMeters * scale) / METERS_PER_DEGREE;

  const layers = report.layers.filter(
    (layer) =>
      ["flow", "flow-main", "watercourses", "stream"].includes(layer.id) &&
      visibleLayers[layer.id] &&
      layer.data.features.length > 0,
  );

  return (
    <figure className="print-map print-only">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT + 38}`}
        role="img"
        aria-label="Szkic mapy działki z proponowanymi miejscami"
      >
        <defs>
          <clipPath id="print-map-clip">
            <rect width={WIDTH} height={HEIGHT} />
          </clipPath>
        </defs>
        <rect width={WIDTH} height={HEIGHT} fill="var(--color-surface)" />
        <image
          onLoad={() => setFailedPhoto(null)}
          onError={() => setFailedPhoto(photoUrl)}
          href={photoUrl}
          width={WIDTH}
          height={HEIGHT}
          preserveAspectRatio="none"
          opacity={0.8}
        />
        <g clipPath="url(#print-map-clip)">
          {layers.map((layer) => {
            const fill = layer.style.kind === "fill";
            return (
              <g key={layer.id}>
                {layer.data.features.map((feature, index) => {
                  if (feature.geometry.type === "Point") {
                    const anchor = anchorOf(feature.geometry);
                    if (!anchor) return null;
                    const [x, y] = project(anchor);
                    return (
                      <circle
                        // biome-ignore lint/suspicious/noArrayIndexKey: features have no stable id.
                        key={index}
                        cx={x}
                        cy={y}
                        r={4}
                        fill={layerColor(layer)}
                      />
                    );
                  }
                  return (
                    <path
                      // biome-ignore lint/suspicious/noArrayIndexKey: features have no stable id.
                      key={index}
                      d={geometryPath(feature.geometry, project)}
                      fill={fill ? layerColor(layer) : "none"}
                      fillOpacity={
                        fill ? (layer.style.fill_opacity ?? 0.35) : 0
                      }
                      stroke={layerColor(layer)}
                      strokeWidth={
                        fill
                          ? Math.min(layer.style.weight ?? 1, 1.5)
                          : Math.min(layer.style.weight ?? 2, 4)
                      }
                      strokeOpacity={fill && layer.style.weight === 0 ? 0 : 0.9}
                      strokeDasharray={layer.style.dash ?? undefined}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  );
                })}
              </g>
            );
          })}
          <path
            d={geometryPath(report.parcel.geometry, project)}
            fill="var(--color-parcel-fill)"
            fillOpacity={0.08}
            stroke="var(--color-parcel-stroke)"
            strokeWidth={2.5}
          />
          {actions.map((action) => {
            const anchor = action.location ? anchorOf(action.location) : null;
            if (!anchor) return null;
            const [x, y] = project(anchor);
            return (
              <g key={action.id} className={`print-pin pin-${action.kind}`}>
                {action.id === priorityId && (
                  <circle
                    className="print-priority-ring"
                    cx={x}
                    cy={y}
                    r={16}
                  />
                )}
                <circle
                  cx={x}
                  cy={y}
                  r={11}
                  stroke="var(--color-surface)"
                  strokeWidth={2}
                />
                <text x={x} y={y + 3.5} textAnchor="middle">
                  {action.id}
                </text>
              </g>
            );
          })}
        </g>
        <g className="print-scale" transform={`translate(16 ${HEIGHT + 23})`}>
          <rect
            x={-6}
            y={-16}
            width={scalePx + 12}
            height={26}
            fill="var(--color-surface)"
            opacity={0.85}
            rx={4}
          />
          <line
            x1={0}
            x2={scalePx}
            y1={0}
            y2={0}
            stroke="var(--color-text)"
            strokeWidth={2}
          />
          <text x={scalePx / 2} y={-5} textAnchor="middle">
            {scaleMeters} m
          </text>
        </g>
        <g
          className="print-north"
          transform={`translate(${WIDTH - 24} ${HEIGHT + 16})`}
        >
          <path d="M0,-12 L6,6 L0,2 L-6,6 Z" fill="var(--color-text)" />
          <text y={18} textAnchor="middle">
            N
          </text>
        </g>
      </svg>
      <figcaption>
        <span>
          <i style={{ backgroundColor: "var(--color-parcel-stroke)" }} />
          Granica działki
        </span>
        {layers.map((layer) => (
          <span key={layer.id}>
            <i style={{ backgroundColor: layerColor(layer) }} />
            {layer.title}
          </span>
        ))}
        <small>
          {failedPhoto === photoUrl
            ? "Podkład GUGiK niedostępny. Na mapie widoczne są warstwy raportu."
            : "Ortofotomapa © GUGiK"}
        </small>
      </figcaption>
    </figure>
  );
}
