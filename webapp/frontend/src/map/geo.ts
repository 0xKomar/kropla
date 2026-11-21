import type { Geometry } from "../api/types";

export type LonLat = [number, number];

/** Flattens any GeoJSON geometry into its positions ([lon, lat]). */
export function positionsOf(geometry: Geometry): LonLat[] {
  const out: LonLat[] = [];
  const walk = (node: unknown): void => {
    if (!Array.isArray(node)) return;
    if (
      node.length >= 2 &&
      typeof node[0] === "number" &&
      typeof node[1] === "number"
    ) {
      out.push([node[0], node[1]]);
      return;
    }
    for (const child of node) walk(child);
  };
  walk(geometry.coordinates);
  return out;
}

export interface Extent {
  west: number;
  south: number;
  east: number;
  north: number;
}

export function extentOf(geometries: Geometry[]): Extent | null {
  let extent: Extent | null = null;
  for (const geometry of geometries) {
    for (const [lon, lat] of positionsOf(geometry)) {
      if (!extent) {
        extent = { west: lon, south: lat, east: lon, north: lat };
      } else {
        extent.west = Math.min(extent.west, lon);
        extent.east = Math.max(extent.east, lon);
        extent.south = Math.min(extent.south, lat);
        extent.north = Math.max(extent.north, lat);
      }
    }
  }
  return extent;
}

/** A representative point for a marker: the point itself, a line's middle vertex or the extent centre. */
export function anchorOf(geometry: Geometry): LonLat | null {
  const positions = positionsOf(geometry);
  if (positions.length === 0) return null;
  if (geometry.type === "Point" || geometry.type === "MultiPoint") {
    return positions[0] ?? null;
  }
  if (geometry.type === "LineString") {
    const a = positions[Math.floor((positions.length - 1) / 2)];
    const b = positions[Math.ceil((positions.length - 1) / 2)];
    if (!a || !b) return null;
    return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  }
  const extent = extentOf([geometry]);
  if (!extent) return null;
  return [(extent.west + extent.east) / 2, (extent.south + extent.north) / 2];
}
