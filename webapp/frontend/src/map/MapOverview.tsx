import L from "leaflet";
import { useEffect, useRef } from "react";
import type { ParcelSummary } from "../api/types";
import { CloseIcon } from "../ui/icons";
import { createBaseLayer } from "./baseLayers";

interface MapOverviewProps {
  mainMap: L.Map;
  parcels: ParcelSummary[];
  onClose: () => void;
}

export function MapOverview({ mainMap, parcels, onClose }: MapOverviewProps) {
  const container = useRef<HTMLDivElement>(null);
  const overview = useRef<L.Map | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const map = L.map(container.current, {
      zoomControl: false,
      dragging: false,
      scrollWheelZoom: false,
      boxZoom: false,
      doubleClickZoom: false,
      touchZoom: false,
      keyboard: false,
      zoomSnap: 0,
      attributionControl: false,
    }).setView(mainMap.getCenter(), 3);
    createBaseLayer("map").addTo(map);
    const viewport = L.rectangle(mainMap.getBounds(), {
      color: "var(--color-map-extent)",
      fill: false,
      interactive: false,
      weight: 2,
    }).addTo(map);

    function sync() {
      map.setView(mainMap.getCenter(), Math.max(3, mainMap.getZoom() - 3), {
        animate: false,
      });
      viewport.setBounds(mainMap.getBounds());
    }

    mainMap.on("moveend resize", sync);
    map.on("click", (event: L.LeafletMouseEvent) =>
      mainMap.panTo(event.latlng),
    );
    overview.current = map;
    sync();
    return () => {
      mainMap.off("moveend resize", sync);
      map.remove();
      overview.current = null;
    };
  }, [mainMap]);

  useEffect(() => {
    if (!overview.current) return;
    const map = overview.current;
    const boundaries = parcels.map((parcel) =>
      L.geoJSON(parcel.geometry as unknown as Parameters<typeof L.geoJSON>[0], {
        style: {
          color: "var(--color-parcel-stroke)",
          weight: 2,
          fillColor: "var(--color-parcel-fill)",
          fillOpacity: 1,
        },
        interactive: false,
      }).addTo(map),
    );
    return () => {
      boundaries.forEach((boundary) => {
        boundary.remove();
      });
    };
  }, [parcels]);

  return (
    <section className="atlas-overview no-print" aria-label="Mapa przeglądowa">
      <header>
        <span>Mapa przeglądowa</span>
        <button
          type="button"
          aria-label="Zamknij mapę przeglądową"
          onClick={onClose}
        >
          <CloseIcon size={16} />
        </button>
      </header>
      <div className="overview-map" ref={container} aria-hidden="true" />
      <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>
    </section>
  );
}
