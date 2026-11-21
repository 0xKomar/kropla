import { useId } from "react";
import type { Crop, CropCode, ParcelSummary, TerrainMode } from "../api/types";
import { formatHectares, isoDay, minAnalysisDay } from "../lib/format";
import { Disclosure } from "../ui/controls";
import { BackIcon, CloseIcon, DropIcon } from "../ui/icons";

interface ParcelCardProps {
  parcel: ParcelSummary;
  crops: Crop[];
  crop: CropCode;
  date: string;
  dateOptionsOpen: boolean;
  terrainMode: TerrainMode;
  onTerrainModeChange: (mode: TerrainMode) => void;
  onDateOptionsChange: (open: boolean) => void;
  onCropChange: (crop: CropCode) => void;
  onDateChange: (date: string) => void;
  onSubmit: () => void;
  onClose: () => void;
  onBackToReport?: (() => void) | undefined;
}

export function ParcelCard({
  parcel,
  crops,
  crop,
  date,
  dateOptionsOpen,
  terrainMode,
  onTerrainModeChange,
  onDateOptionsChange,
  onCropChange,
  onDateChange,
  onSubmit,
  onClose,
  onBackToReport,
}: ParcelCardProps) {
  const cropId = useId();
  const dateId = useId();
  const today = new Date();
  const max = isoDay(today);
  const min = minAnalysisDay(today);

  const place = [parcel.precinct, parcel.commune && `gm. ${parcel.commune}`]
    .filter(Boolean)
    .join(" · ");

  return (
    <form
      className="parcel-card"
      aria-labelledby="parcel-title"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <div className="card-topbar">
        {onBackToReport ? (
          <button
            type="button"
            className="text-button"
            onClick={onBackToReport}
          >
            <BackIcon size={16} />
            Wróć do raportu
          </button>
        ) : (
          <span className="eyebrow">Wybrana działka</span>
        )}
        <button
          type="button"
          className="icon-button"
          aria-label="Zamknij"
          onClick={onClose}
        >
          <CloseIcon size={16} />
        </button>
      </div>
      <h2 id="parcel-title" className="parcel-title">
        Działka {parcel.number}
      </h2>
      {place ? <p className="parcel-place">{place}</p> : null}
      <dl className="parcel-facts">
        <div>
          <dt>Powierzchnia</dt>
          <dd>{formatHectares(parcel.area_ha)}</dd>
        </div>
        {parcel.county ? (
          <div>
            <dt>Powiat</dt>
            <dd>{parcel.county}</dd>
          </div>
        ) : null}
      </dl>

      <label className="field" htmlFor={cropId}>
        <span className="field-label">Co tu rośnie?</span>
        <select
          id={cropId}
          className="select"
          value={crop}
          onChange={(event) => onCropChange(event.target.value as CropCode)}
        >
          {crops.map((option) => (
            <option key={option.code} value={option.code}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <Disclosure
        summary="Więcej opcji"
        className="disclosure options"
        open={dateOptionsOpen}
        onToggle={onDateOptionsChange}
      >
        <label className="field" htmlFor={dateId}>
          <span className="field-label">Data analizy</span>
          <input
            id={dateId}
            className="input"
            type="date"
            min={min}
            max={max}
            value={date}
            onChange={(event) => onDateChange(event.target.value || max)}
          />
          <span className="field-hint">
            Domyślnie dzisiaj. Możesz cofnąć się do 10 lat wstecz.
          </span>
        </label>
        <label className="field">
          <span className="field-label">
            <input
              type="checkbox"
              checked={terrainMode === "overview"}
              onChange={(event) =>
                onTerrainModeChange(
                  event.target.checked ? "overview" : "native",
                )
              }
            />{" "}
            Użyj poglądowego modelu terenu (siatka 5 m)
          </span>
          <span className="field-hint">
            Bilans pozostaje dostępny. Raport pomija lokalizacje budowy i
            szczegółowe mapy ryzyka.
          </span>
        </label>
      </Disclosure>

      <button type="submit" className="button button-primary button-block">
        <DropIcon size={18} />
        Sprawdź wodę na tej działce
      </button>
      <p className="parcel-id">Nr TERYT: {parcel.id}</p>
    </form>
  );
}
