import { type CSSProperties, useEffect, useId, useRef } from "react";
import type { LayerGroup, MapLayer } from "../api/types";
import { layerGroupLabels } from "../lib/format";
import { CADASTRE_MIN_ZOOM, type OverlayState } from "../map/baseLayers";
import type { CadastreStatus } from "../map/cadastreStatus";
import { layerColor } from "../map/layerColors";
import {
  type TopographyId,
  topographyDescription,
  topographyIdOf,
  topographyOptions,
  topographyScale,
} from "../map/topography";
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
  topographyStatus: Partial<Record<TopographyId, CadastreStatus>>;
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

const topographyMessages: Partial<Record<CadastreStatus, string>> = {
  error: "Źródło chwilowo nie odpowiada",
  partial: "Część kafli jest chwilowo niedostępna",
  empty: "Brak obiektów w pobranych kaflach",
  loading: "Pobieranie kafli",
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
  topographyStatus,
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
      <div className="layer-group">
        <h3 className="layer-group-title">Topografia</h3>
        {topographyOptions.map(({ id, label }) => {
          const scale = topographyScale(id, zoom);
          const reportLayers = layers.filter(
            (layer) => topographyIdOf(layer.id) === id,
          );
          const checked = Boolean(
            overlays.topography[id] ||
              reportLayers.some((layer) => visibleLayers[layer.id]),
          );
          const source = topographyDescription(id, scale);
          const status =
            checked && scale !== "zoom" ? topographyStatus[id] : undefined;
          const fallback = scale === "detail" && reportLayers.length > 0;
          const message =
            fallback && (status === "error" || status === "empty")
              ? "Widoczne dane z raportu"
              : status
                ? topographyMessages[status]
                : undefined;
          return (
            <Switch
              key={id}
              label={label}
              description={message ? `${source} · ${message}` : source}
              checked={checked}
              onChange={(show) => {
                onOverlaysChange({
                  ...overlays,
                  topography: { ...overlays.topography, [id]: show },
                });
                if (!show) {
                  for (const layer of reportLayers) {
                    if (visibleLayers[layer.id]) onLayerToggle(layer.id, false);
                  }
                }
              }}
            />
          );
        })}
      </div>
      {groups.map((group) => {
        const inGroup = layers.filter(
          (layer) => layer.group === group && !topographyIdOf(layer.id),
        );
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
