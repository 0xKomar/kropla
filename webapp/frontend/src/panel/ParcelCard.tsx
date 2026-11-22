import { useId } from "react";
import type { Crop, CropCode, ParcelSummary } from "../api/types";
import { formatHectares, isoDay, minAnalysisDay } from "../lib/format";
import { Disclosure } from "../ui/controls";
import { BackIcon, CloseIcon, DropIcon, PlusIcon } from "../ui/icons";

interface ParcelCardProps {
  parcel: ParcelSummary;
  parcels: ParcelSummary[];
  addingParcel: boolean;
  crops: Crop[];
  crop: CropCode;
  date: string;
  dateOptionsOpen: boolean;
  onDateOptionsChange: (open: boolean) => void;
  onCropChange: (crop: CropCode) => void;
  onDateChange: (date: string) => void;
  onSubmit: () => void;
  onClose: () => void;
  onAddParcel: () => void;
  onCancelAdd: () => void;
  onRemoveParcel: (id: string) => void;
  onBackToReport?: (() => void) | undefined;
  fieldName?: string;
  onFieldNameChange?: (name: string) => void;
  saveToFields?: boolean;
  onSaveToFieldsChange?: (save: boolean) => void;
}

export function ParcelCard({
  parcel,
  parcels,
  addingParcel,
  crops,
  crop,
  date,
  dateOptionsOpen,
  onDateOptionsChange,
  onCropChange,
  onDateChange,
  onSubmit,
  onClose,
  onAddParcel,
  onCancelAdd,
  onRemoveParcel,
  onBackToReport,
  fieldName = "",
  onFieldNameChange,
  saveToFields = false,
  onSaveToFieldsChange,
}: ParcelCardProps) {
  const cropId = useId();
  const nameId = useId();
  const saveId = useId();
  const dateId = useId();
  const today = new Date();
  const max = isoDay(today);
  const min = minAnalysisDay(today);

  const place = [parcel.precinct, parcel.commune && `gm. ${parcel.commune}`]
    .filter(Boolean)
    .join(" · ");
  const multiple = parcels.length > 1;
  const totalArea = parcels.reduce((sum, item) => sum + item.area_ha, 0);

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
          <span className="eyebrow">
            {multiple ? "Wybrane działki" : "Wybrana działka"}
          </span>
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
        {multiple
          ? `Wybrane działki (${parcels.length})`
          : `Działka ${parcel.number}`}
      </h2>
      {!multiple && place ? <p className="parcel-place">{place}</p> : null}
      <dl className="parcel-facts">
        <div>
          <dt>{multiple ? "Suma powierzchni" : "Powierzchnia"}</dt>
          <dd>{formatHectares(multiple ? totalArea : parcel.area_ha)}</dd>
        </div>
        {!multiple && parcel.county ? (
          <div>
            <dt>Powiat</dt>
            <dd>{parcel.county}</dd>
          </div>
        ) : null}
      </dl>

      {multiple ? (
        <ul className="parcel-selection" aria-label="Wybrane działki">
          {parcels.map((item) => (
            <li key={item.id}>
              <span>
                <strong>Działka {item.number}</strong>
                <small>
                  {[item.precinct, item.commune, item.id]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </span>
              <button
                type="button"
                className="icon-button"
                aria-label={`Usuń działkę ${item.number}, ${item.id}`}
                onClick={() => onRemoveParcel(item.id)}
              >
                <CloseIcon size={16} />
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {addingParcel ? (
        <div className="parcel-add-hint" role="status">
          <span>Wpisz numer kolejnej działki lub kliknij ją na mapie.</span>
          <button type="button" className="text-button" onClick={onCancelAdd}>
            Anuluj
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="button button-secondary parcel-add"
          onClick={onAddParcel}
          disabled={parcels.length >= 10}
        >
          <PlusIcon size={16} />
          {parcels.length >= 10
            ? "Maksymalnie 10 działek"
            : "Dodaj kolejną działkę"}
        </button>
      )}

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
        {multiple ? (
          <span className="field-hint">
            Wybierz jedną uprawę dla całego obszaru.
          </span>
        ) : null}
      </label>

      {!multiple && onSaveToFieldsChange ? (
        <div className="field">
          <label className="field-save" htmlFor={saveId}>
            <input
              id={saveId}
              type="checkbox"
              checked={saveToFields}
              onChange={(event) => onSaveToFieldsChange(event.target.checked)}
            />
            <span className="field-label">Zapisz w moich polach</span>
          </label>
          {saveToFields && onFieldNameChange ? (
            <>
              <label className="visually-hidden" htmlFor={nameId}>
                Nazwa pola
              </label>
              <input
                id={nameId}
                className="input"
                type="text"
                maxLength={40}
                placeholder={`Działka ${parcel.number}`}
                value={fieldName}
                onChange={(event) => onFieldNameChange(event.target.value)}
              />
            </>
          ) : null}
        </div>
      ) : null}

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
      </Disclosure>

      <button type="submit" className="button button-primary button-block">
        <DropIcon size={18} />
        {multiple
          ? "Sprawdź wodę na całym obszarze"
          : "Sprawdź wodę na tej działce"}
      </button>
      {!multiple ? <p className="parcel-id">Nr TERYT: {parcel.id}</p> : null}
    </form>
  );
}
