import { useEffect, useRef } from "react";
import { type BaseMapId, baseMapOptions } from "../map/baseLayers";
import { ChevronIcon, LayersIcon, MountainIcon } from "./icons";

interface BaseMapPickerProps {
  value: BaseMapId;
  onChange: (id: BaseMapId) => void;
}

export function BaseMapPicker({ value, onChange }: BaseMapPickerProps) {
  const details = useRef<HTMLDetailsElement>(null);
  const summary = useRef<HTMLElement>(null);

  useEffect(() => {
    const handleOutside = (event: PointerEvent) => {
      const element = details.current;
      if (
        element?.open &&
        event.target instanceof Node &&
        !element.contains(event.target)
      ) {
        element.open = false;
      }
    };
    document.addEventListener("pointerdown", handleOutside);
    return () => document.removeEventListener("pointerdown", handleOutside);
  }, []);

  function close() {
    if (details.current) details.current.open = false;
    summary.current?.focus();
  }

  return (
    <details
      className="basemap no-print"
      ref={details}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !details.current?.open) return;
        event.stopPropagation();
        close();
      }}
    >
      <summary className="base-trigger" ref={summary} aria-label="Podkład mapy">
        <span className={`base-symbol base-${value}`} aria-hidden="true">
          {value === "relief" ? <MountainIcon /> : <LayersIcon />}
        </span>
        <span className="base-label">
          {baseMapOptions.find((option) => option.value === value)?.label}
        </span>
        <ChevronIcon className="base-chevron" size={14} />
      </summary>
      <fieldset className="base-options">
        <legend className="visually-hidden">Wybierz podkład mapy</legend>
        {baseMapOptions.map((option) => (
          <label key={option.value}>
            <input
              type="radio"
              name="atlas-base"
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
            />
            {option.label}
          </label>
        ))}
      </fieldset>
    </details>
  );
}
