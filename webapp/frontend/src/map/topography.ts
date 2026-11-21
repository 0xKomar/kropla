import L from "leaflet";
import mainRivers from "./assets/polish-main-rivers.webp";

const BDOT =
  "https://mapy.geoportal.gov.pl/wss/service/pub/guest/kompozycja_BDOT10k_WMS/MapServer/WMSServer";
const GDDKIA = "https://mapy.geoportal.gov.pl/wss/ext/GDDKiA/SiecDrogowa";
const bdotCredit =
  '© <a href="https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/">GUGiK (BDOT10k)</a>';
const roadsCredit =
  '© <a href="https://www.gov.pl/web/gugik/aktualizacja-uslugi-gddkia-siec-drogowa">GDDKiA</a>';

export const topographyOptions = [
  { id: "watercourses", label: "Rowy i cieki" },
  { id: "roads", label: "Drogi" },
  { id: "railways", label: "Kolej" },
  { id: "water", label: "Stawy i inne wody" },
  { id: "forest", label: "Lasy i zadrzewienia" },
  { id: "buildings", label: "Budynki" },
] as const;

export type TopographyId = (typeof topographyOptions)[number]["id"];
export type TopographyScale = "overview" | "detail" | "zoom";

export function isTopographyLayer(id: string): id is TopographyId {
  return topographyOptions.some((layer) => layer.id === id);
}

// Archived examples use different IDs for the same provider categories.
export function topographyIdOf(id: string): TopographyId | undefined {
  if (id === "stream") return "watercourses";
  if (id === "surface-water") return "water";
  return isTopographyLayer(id) ? id : undefined;
}

const detailLayers: Record<TopographyId, string> = {
  watercourses: "rz,rzOk,row,kan,kanOkr",
  roads: "DrDGr,DrLGr,JDrLNUt,JDLNTw,JDrZTw,JDrG,JDrEk,JAu",
  railways: "LKNc,LKBu,LKWs,TSt,LKNelJ,LKNelD,LKNelW,LKZelJ,LKZelD,LKZelW",
  water: "WPow",
  forest: "TLes",
  buildings: "BudZr,BudGo,BudPWy,BudP2,BudP1,BudUWy,BudU,BudMWy,BudMJ,BudMW",
};

// Paint land/water areas first, then structures and linework so each stays legible.
const drawingOrder: TopographyId[] = [
  "forest",
  "water",
  "buildings",
  "watercourses",
  "roads",
  "railways",
];
export const TOPOGRAPHY_DETAIL_ZOOM = 14;

export function topographyScale(
  id: TopographyId,
  zoom: number,
): TopographyScale {
  if (zoom >= TOPOGRAPHY_DETAIL_ZOOM) return "detail";
  if (id === "roads" || id === "watercourses") return "overview";
  return "zoom";
}

export function topographyDescription(
  id: TopographyId,
  scale: TopographyScale,
): string {
  if (scale === "zoom") return "Przybliż mapę, aby zobaczyć tę warstwę";
  if (scale === "overview" && id === "roads")
    return "Główne drogi krajowe · GDDKiA";
  if (scale === "overview" && id === "watercourses")
    return "Główne rzeki · Wody Polskie (podgląd)";
  return "Mapa topograficzna · GUGiK";
}

export function createMainRiversLayer(): L.ImageOverlay {
  // Wody Polskie WMS Glowne_Rzeki, GetMap EPSG:4326 (1024×768), reprojected
  // to EPSG:3857 to keep river positions aligned with the map at country scale.
  return L.imageOverlay(
    mainRivers,
    [
      [48.6, 14.0],
      [55.0, 24.3],
    ],
    {
      alt: "Główne rzeki Polski",
      className: "topography-main-rivers",
      pane: "topography-wms",
      attribution:
        '© <a href="https://integracja.gugik.gov.pl/cgi-bin/wodypolskie?SERVICE=WMS&amp;REQUEST=GetCapabilities">Wody Polskie · główne rzeki</a>',
    },
  );
}

export function createTopographyTiles(
  ids: TopographyId[],
  kind: "detail" | "overview",
  oversized: boolean,
): L.TileLayer.WMS {
  const nationwide = kind === "overview";
  const layers = nationwide
    ? "glowne,glownep,ekspresowe,autostrady"
    : drawingOrder
        .filter((id) => ids.includes(id))
        .map((id) => detailLayers[id])
        .join(",");
  const tileSize = 512;
  const layer = L.tileLayer.wms(nationwide ? GDDKIA : BDOT, {
    layers,
    format: "image/png",
    transparent: true,
    version: "1.1.1",
    crossOrigin: "anonymous",
    className: nationwide ? "topography-roads-overview" : "topography-bdot",
    pane: "topography-wms",
    tileSize,
    updateWhenIdle: true,
    maxZoom: 20,
    attribution: nationwide ? roadsCredit : bdotCredit,
  });
  return oversized
    ? layer.setParams(
        { layers, width: 2 * tileSize, height: 2 * tileSize },
        true,
      )
    : layer;
}
