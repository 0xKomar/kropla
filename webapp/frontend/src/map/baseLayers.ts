import L from "leaflet";

export type BaseMapId = "photo" | "map" | "relief";

export interface OverlayState {
  cadastre: boolean;
  soil: boolean;
}

export const baseMapOptions: { value: BaseMapId; label: string }[] = [
  { value: "photo", label: "Ortofotomapa" },
  { value: "map", label: "Mapa" },
  { value: "relief", label: "Rzeźba terenu" },
];

/** Cadastral parcels are only drawn from this zoom on. */
export const CADASTRE_MIN_ZOOM = 15;

const GEOPORTAL = "https://mapy.geoportal.gov.pl/wss/service";

/** Below this zoom the "Zdjęcie" base map falls back to OSM. */
export const PHOTO_MIN_ZOOM = 12;

const osm = ({ maxZoom = 20 }: { maxZoom?: number } = {}) =>
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom,
    maxNativeZoom: 19,
    attribution: "© autorzy OpenStreetMap",
  });

export function createBaseLayer(id: BaseMapId): L.Layer {
  switch (id) {
    case "photo":
      // The orthophoto is slow and patchy for the whole country, so zoomed-out views use OSM.
      return L.layerGroup([
        osm({ maxZoom: PHOTO_MIN_ZOOM - 0.5 }),
        L.tileLayer.wms(`${GEOPORTAL}/PZGIK/ORTO/WMS/StandardResolution`, {
          layers: "Raster",
          format: "image/jpeg",
          tileSize: 512,
          minZoom: PHOTO_MIN_ZOOM,
          maxZoom: 20,
          attribution: "Ortofotomapa © GUGiK",
        }),
      ]);
    case "map":
      return osm();
    case "relief":
      // OpenTopoMap already carries hillshade and contours, so the view stays useful
      // even when the GUGiK shaded-relief service is slow.
      return L.layerGroup([
        L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
          subdomains: "abc",
          maxZoom: 20,
          maxNativeZoom: 17,
          attribution: "© OpenTopoMap (CC-BY-SA), © autorzy OpenStreetMap",
        }),
        L.tileLayer.wms(`${GEOPORTAL}/PZGIK/NMT/GRID1/WMS/ShadedRelief`, {
          layers: "Raster",
          format: "image/png",
          transparent: true,
          opacity: 0.5,
          maxZoom: 20,
          attribution: "Cieniowanie NMT © GUGiK",
        }),
      ]);
  }
}

export function createCadastreLayer(): L.TileLayer.WMS {
  return L.tileLayer.wms(
    "https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow",
    {
      layers: "dzialki,numery_dzialek",
      format: "image/png",
      transparent: true,
      tileSize: 512,
      minZoom: CADASTRE_MIN_ZOOM,
      maxZoom: 20,
      attribution: "Działki © GUGiK (KIEG)",
    },
  );
}

export function createSoilLayer(): L.TileLayer.WMS {
  return L.tileLayer.wms(
    `${GEOPORTAL}/pub/guest/MapaGlebowoRolnicza/MapServer/WMSServer`,
    {
      layers: "0",
      format: "image/png",
      transparent: true,
      opacity: 0.6,
      tileSize: 512,
      maxZoom: 20,
      attribution: "Mapa glebowo-rolnicza © GUGiK",
    },
  );
}
