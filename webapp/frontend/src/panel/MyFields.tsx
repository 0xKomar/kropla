import { useState } from "react";
import type { Crop } from "../api/types";
import { cropFallbackLabels, formatHectares } from "../lib/format";
import type { SavedField } from "../lib/myFields";
import { CloseIcon, LeafIcon } from "../ui/icons";

interface MyFieldsProps {
  fields: SavedField[];
  crops: Crop[];
  activeId?: string | null;
  onOpen: (field: SavedField) => void;
  /** Analyses several saved fields as one area (up to 10). */
  onOpenMany?: (fields: SavedField[]) => void;
  onRemove: (id: string) => void;
}

const MAX_TOGETHER = 10;

/** The farmer's saved fields: one tap re-runs the analysis with the crop set there. */
export function MyFields({
  fields,
  crops,
  activeId,
  onOpen,
  onOpenMany,
  onRemove,
}: MyFieldsProps) {
  const [picked, setPicked] = useState<string[]>([]);
  const chosen = fields.filter((f) => picked.includes(f.id));
  const label = (code: SavedField["crop"]) =>
    crops.find((c) => c.code === code)?.label ?? cropFallbackLabels[code];
  if (fields.length === 0) {
    return (
      <section className="my-fields" aria-labelledby="my-fields-title">
        <h2 className="my-fields-title" id="my-fields-title">
          Moje pola
        </h2>
        <p className="muted">
          Wybierz działkę na mapie i zapisz ją z uprawą, która na niej rośnie.
        </p>
      </section>
    );
  }
  return (
    <section className="my-fields" aria-labelledby="my-fields-title">
      <h2 className="my-fields-title" id="my-fields-title">
        Moje pola
      </h2>
      <ul>
        {fields.map((field) => (
          <li className="my-field" key={field.id}>
            {onOpenMany && fields.length > 1 ? (
              <input
                type="checkbox"
                className="my-field-pick"
                aria-label={`Zaznacz ${field.name} do wspólnej analizy`}
                checked={picked.includes(field.id)}
                disabled={
                  !picked.includes(field.id) && picked.length >= MAX_TOGETHER
                }
                onChange={(event) =>
                  setPicked((current) =>
                    event.target.checked
                      ? [...current, field.id]
                      : current.filter((id) => id !== field.id),
                  )
                }
              />
            ) : null}
            <button
              type="button"
              className="my-field-open"
              aria-current={field.id === activeId ? "true" : undefined}
              onClick={() => onOpen(field)}
            >
              <span className="my-field-icon" aria-hidden="true">
                <LeafIcon size={18} />
              </span>
              <span className="my-field-name">{field.name}</span>
              <span className="my-field-meta">
                {label(field.crop)} · {formatHectares(field.parcel.area_ha)}
              </span>
            </button>
            <button
              type="button"
              className="icon-button"
              aria-label={`Usuń ${field.name} z moich pól`}
              onClick={() => onRemove(field.id)}
            >
              <CloseIcon size={16} />
            </button>
          </li>
        ))}
      </ul>
      {onOpenMany && fields.length > 1 ? (
        <button
          type="button"
          className="k-btn k-btn-primary my-fields-together"
          disabled={chosen.length < 2}
          onClick={() => onOpenMany(chosen)}
        >
          {chosen.length < 2
            ? "Zaznacz pola, by policzyć je razem"
            : `Przeanalizuj razem (${chosen.length})`}
        </button>
      ) : null}
    </section>
  );
}
