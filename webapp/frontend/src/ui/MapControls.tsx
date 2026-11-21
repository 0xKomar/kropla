import { useState } from "react";
import { LocationIcon, MinusIcon, MapPinIcon, PlusIcon } from "./icons";

interface MapControlsProps {
  onZoomIn: () => void;
  onZoomOut: () => void;
  onLocate: () => Promise<void>;
  onReset: () => void;
  parcelSelected: boolean;
}

export function MapControls({
  onZoomIn,
  onZoomOut,
  onLocate,
  onReset,
  parcelSelected,
}: MapControlsProps) {
  const [locating, setLocating] = useState(false);
  const [locateError, setLocateError] = useState(false);
  return (
    <nav className="map-controls" aria-label="Widok mapy">
      {locateError ? (
        <p className="location-error" role="alert">
          Nie udało się ustalić lokalizacji.
        </p>
      ) : null}
      <button
        type="button"
        className="tool-button"
        aria-label="Moja lokalizacja"
        title="Moja lokalizacja"
        disabled={locating}
        onClick={() => {
          setLocating(true);
          setLocateError(false);
          onLocate()
            .catch(() => setLocateError(true))
            .finally(() => setLocating(false));
        }}
      >
        <LocationIcon />
      </button>
      <div className="tool-stack">
        <button
          type="button"
          className="tool-button"
          aria-label="Przybliż"
          title="Przybliż"
          onClick={onZoomIn}
        >
          <PlusIcon />
        </button>
        <button
          type="button"
          className="tool-button"
          aria-label="Oddal"
          title="Oddal"
          onClick={onZoomOut}
        >
          <MinusIcon />
        </button>
      </div>
      <button
        type="button"
        className="tool-button"
        aria-label={parcelSelected ? "Wróć do działki" : "Pokaż całą Polskę"}
        title={parcelSelected ? "Wróć do działki" : "Pokaż całą Polskę"}
        onClick={onReset}
      >
        <MapPinIcon />
      </button>
    </nav>
  );
}
