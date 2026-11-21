import { type CSSProperties, useEffect, useId, useRef } from "react";
import type { LayerGroup, MapLayer } from "../api/types";
import { layerGroupLabels } from "../lib/format";
import { CADASTRE_MIN_ZOOM, type OverlayState } from "../map/baseLayers";
import type { CadastreStatus } from "../map/cadastreStatus";
import { layerColor } from "../map/layerColors";
import { Switch } from "./controls";
import { CloseIcon } from "./icons";

interface LayersPanelProps {
  overlays: OverlayState;
  onOverlaysChange: (overlays: OverlayState) => void;
  layers: MapLayer[];
  visibleLayers: Record<string, boolean>;
  onLayerToggle: (id: string, visible: boolean) => void;
  zoom: number;
  cadastreStatus: CadastreStatus;
  panelId: string;
  onClose: () => void;
  parcelNumber?: string | undefined;
  analysis: "settings" | "working" | "error" | null;
  onOpenAnalysis: () => void;
}

const cadastreDescriptions: Record<CadastreStatus, string> = {
  off: "Działki z ewidencji gruntów",
  zoom: "Przybliż mapę, aby zobaczyć granice sąsiednich działek",
  loading: "Pobieranie granic z ewidencji gruntów",
  available: "Granice z ewidencji gruntów",
  empty: "Usługa nie zwróciła granic w tym widoku",
  partial: "Część granic jest chwilowo niedostępna",
  error: "Źródło granic chwilowo nie odpowiada",
};

const groups: LayerGroup[] = ["water", "retention", "risk", "context"];

function Swatch({ layer }: { layer: MapLayer }) {
  const { kind, dash } = layer.style;
  return (
    <span
      className={`swatch swatch-${kind}${dash ? " swatch-dashed" : ""}`}
      style={{ "--swatch": layerColor(layer) } as CSSProperties}
      aria-hidden="true"
    />
  );
}

export function LayersPanel({
  overlays,
  onOverlaysChange,
  layers,
  visibleLayers,
  onLayerToggle,
  zoom,
  cadastreStatus,
  panelId,
  onClose,
  parcelNumber,
  analysis,
  onOpenAnalysis,
}: LayersPanelProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const headingId = useId();

  useEffect(() => {
    panelRef.current?.focus({ preventScroll: true });
  }, []);

  return (
    <div
      ref={panelRef}
      id={panelId}
      className="sheet-pane layers-panel no-print"
      tabIndex={-1}
      role="dialog"
      aria-labelledby={headingId}
    >
      <div className="card-topbar">
        <h2 id={headingId} className="layers-title">
          Warstwy i legenda
        </h2>
        <button
          type="button"
          className="icon-button"
          aria-label="Zamknij warstwy"
          onClick={onClose}
        >
          <CloseIcon size={16} />
        </button>
      </div>
      <div className="layer-group">
        <Switch
          label="Granice działek"
          description={
            zoom < CADASTRE_MIN_ZOOM
              ? cadastreDescriptions.zoom
              : cadastreDescriptions[cadastreStatus]
          }
          checked={overlays.cadastre}
          onChange={(cadastre) => onOverlaysChange({ ...overlays, cadastre })}
        />
        <Switch
          label="Mapa gleb"
          description="Rodzaje gleb i ich przydatność"
          checked={overlays.soil}
          onChange={(soil) => onOverlaysChange({ ...overlays, soil })}
        />
      </div>
      {parcelNumber ? (
        <div className="layer-group layer-context">
          <h3>Działka {parcelNumber}</h3>
          {analysis ? (
            <button
              type="button"
              className="button button-primary button-block"
              onClick={onOpenAnalysis}
            >
              {analysis === "settings"
                ? "Ustawienia działki i analiza"
                : analysis === "working"
                  ? "Pokaż postęp analizy"
                  : "Wróć do analizy"}
            </button>
          ) : null}
          {analysis === "settings" ? (
            <>
              <p className="muted">
                Przykładowe warstwy po analizie, zależnie od dostępnych danych
              </p>
              <ul>
                <li>Którędy spływa woda</li>
                <li>Gdzie stoi woda po deszczu</li>
                <li>Miejsca na zbiornik</li>
              </ul>
            </>
          ) : null}
        </div>
      ) : (
        <p className="muted layers-note">
          Kliknij działkę na mapie lub wyszukaj jej numer, aby rozpocząć
          analizę.
        </p>
      )}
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
    </div>
  );
}
