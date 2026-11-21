import { type CSSProperties, useEffect, useId, useRef, useState } from "react";
import type { LayerGroup, MapLayer } from "../api/types";
import {
  type BaseMapId,
  baseMapOptions,
  CADASTRE_MIN_ZOOM,
  type OverlayState,
} from "../map/baseLayers";
import { layerGroupLabels } from "../lib/format";
import { Segmented, Switch } from "./controls";
import { CloseIcon, LayersIcon } from "./icons";

interface LayersPopoverProps {
  baseMap: BaseMapId;
  onBaseMapChange: (id: BaseMapId) => void;
  overlays: OverlayState;
  onOverlaysChange: (overlays: OverlayState) => void;
  layers: MapLayer[];
  visibleLayers: Record<string, boolean>;
  onLayerToggle: (id: string, visible: boolean) => void;
  zoom: number;
}

const groups: LayerGroup[] = ["water", "retention", "risk", "context"];

function Swatch({ layer }: { layer: MapLayer }) {
  const { kind, color, dash } = layer.style;
  return (
    <span
      className={`swatch swatch-${kind}${dash ? " swatch-dashed" : ""}`}
      style={{ "--swatch": color } as CSSProperties}
      aria-hidden="true"
    />
  );
}

export function LayersPopover({
  baseMap,
  onBaseMapChange,
  overlays,
  onOverlaysChange,
  layers,
  visibleLayers,
  onLayerToggle,
  zoom,
}: LayersPopoverProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  return (
    <div className="layers" ref={rootRef}>
      {open ? (
        <div
          id={panelId}
          className="popover"
          role="dialog"
          aria-label="Warstwy mapy"
        >
          <div className="card-topbar">
            <h2 className="popover-title">Mapa</h2>
            <button
              type="button"
              className="icon-button"
              aria-label="Zamknij"
              onClick={() => setOpen(false)}
            >
              <CloseIcon size={16} />
            </button>
          </div>
          <Segmented
            label="Podkład mapy"
            value={baseMap}
            options={baseMapOptions}
            onChange={onBaseMapChange}
          />
          <div className="layer-group">
            <Switch
              label="Granice działek"
              description={
                zoom < CADASTRE_MIN_ZOOM
                  ? "Widoczne po przybliżeniu mapy"
                  : "Działki z ewidencji gruntów"
              }
              checked={overlays.cadastre}
              onChange={(cadastre) =>
                onOverlaysChange({ ...overlays, cadastre })
              }
            />
            <Switch
              label="Mapa gleb"
              description="Rodzaje gleb i ich przydatność"
              checked={overlays.soil}
              onChange={(soil) => onOverlaysChange({ ...overlays, soil })}
            />
          </div>
          {groups.map((group) => {
            const inGroup = layers.filter((layer) => layer.group === group);
            if (inGroup.length === 0) return null;
            return (
              <div key={group} className="layer-group">
                <h3 className="layer-group-title">{layerGroupLabels[group]}</h3>
                {inGroup.map((layer) => (
                  <Switch
                    key={layer.id}
                    leading={<Swatch layer={layer} />}
                    label={layer.title}
                    description={layer.description}
                    checked={Boolean(visibleLayers[layer.id])}
                    onChange={(visible) => onLayerToggle(layer.id, visible)}
                  />
                ))}
              </div>
            );
          })}
          {layers.length === 0 ? (
            <p className="muted popover-note">
              Warstwy z analizą pojawią się po przygotowaniu raportu.
            </p>
          ) : null}
        </div>
      ) : null}
      <button
        ref={buttonRef}
        type="button"
        className="glass-button layers-button"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-label="Warstwy mapy"
        title="Warstwy mapy"
        onClick={() => setOpen(!open)}
      >
        <LayersIcon />
      </button>
    </div>
  );
}
