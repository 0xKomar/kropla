import type { MapLayer } from "../api/types";

/** One Atlas color for each map role across the map, legend, and print. */
const layerRoles: Record<string, string> = {
  parcel: "--color-parcel-stroke",
  flow: "--color-runoff",
  "flow-main": "--color-runoff",
  "flow-minor": "--color-runoff",
  inflow_points: "--color-runoff",
  watercourses: "--color-water",
  water: "--color-water",
  depressions: "--color-depression",
  ponds: "--color-point-marker",
  pond_basins: "--color-depression",
  "pond-basins": "--color-depression",
  weirs: "--color-point-marker",
  weir_basins: "--color-depression",
  "weir-basins": "--color-depression",
  windbreak: "--color-vegetation",
  shelter: "--color-vegetation",
  risk_erosion: "--color-erosion",
  risk_waterlogging: "--color-water",
  risk_drying: "--color-drying",
  neighbours: "--color-map-highlight",
  exclusion: "--color-map-context",
  search_radius: "--color-map-extent",
  roads: "--color-map-context",
  forest: "--color-vegetation",
  buildings: "--color-erosion",
};

const groupRoles: Record<MapLayer["group"], string> = {
  context: "--color-map-context",
  risk: "--color-erosion",
  retention: "--color-depression",
  water: "--color-water",
};

export function layerColor(layer: Pick<MapLayer, "id" | "group">): string {
  return `var(${layerRoles[layer.id] ?? groupRoles[layer.group]})`;
}
