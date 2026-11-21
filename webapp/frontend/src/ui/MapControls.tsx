import { useState } from "react";
import { LocationIcon, MinusIcon, PlusIcon } from "./icons";

interface MapControlsProps {
  onZoomIn: () => void;
  onZoomOut: () => void;
  onLocate: () => Promise<void>;
}

export function MapControls({
  onZoomIn,
  onZoomOut,
  onLocate,
}: MapControlsProps) {
  const [locating, setLocating] = useState(false);
  return (
    <div className="map-controls">
      <button
        type="button"
        className="glass-button"
        aria-label="Moja lokalizacja"
        title="Moja lokalizacja"
        disabled={locating}
        onClick={() => {
          setLocating(true);
          onLocate()
            .catch(() => undefined)
            .finally(() => setLocating(false));
        }}
      >
        <LocationIcon />
      </button>
      <div className="glass-stack">
        <button
          type="button"
          className="glass-button"
          aria-label="Przybliż"
          title="Przybliż"
          onClick={onZoomIn}
        >
          <PlusIcon />
        </button>
        <button
          type="button"
          className="glass-button"
          aria-label="Oddal"
          title="Oddal"
          onClick={onZoomOut}
        >
          <MinusIcon />
        </button>
      </div>
    </div>
  );
}
