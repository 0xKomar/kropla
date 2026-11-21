import { type ReactNode, useId, useState } from "react";
import { ChevronIcon } from "./icons";

interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  description?: ReactNode;
  leading?: ReactNode;
  disabled?: boolean;
}

/** macOS-style toggle row: the whole row is the hit target. */
export function Switch({
  checked,
  onChange,
  label,
  description,
  leading,
  disabled = false,
}: SwitchProps) {
  const id = useId();
  return (
    <label className="switch-row" htmlFor={id}>
      {leading}
      <span className="switch-text">
        <span className="switch-label">{label}</span>
        {description ? (
          <span className="switch-description">{description}</span>
        ) : null}
      </span>
      <input
        id={id}
        type="checkbox"
        role="switch"
        aria-checked={checked}
        className="switch-input"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="switch-track" aria-hidden="true">
        <span className="switch-thumb" />
      </span>
    </label>
  );
}

interface SegmentedProps<T extends string> {
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  label: string;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: SegmentedProps<T>) {
  const name = useId();
  return (
    <fieldset className="segmented">
      <legend className="visually-hidden">{label}</legend>
      {options.map((option) => (
        <label key={option.value} className="segment">
          <input
            type="radio"
            className="segment-input"
            name={name}
            value={option.value}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          <span>{option.label}</span>
        </label>
      ))}
    </fieldset>
  );
}

interface DisclosureProps {
  summary: ReactNode;
  children: ReactNode;
  open?: boolean;
  defaultOpen?: boolean;
  onToggle?: (open: boolean) => void;
  className?: string;
}

/**
 * Disclosure with a rotating chevron. Content stays in the DOM (hidden) so the print
 * stylesheet can show it.
 */
export function Disclosure({
  summary,
  children,
  open,
  defaultOpen = false,
  onToggle,
  className = "disclosure",
}: DisclosureProps) {
  const [ownOpen, setOwnOpen] = useState(defaultOpen);
  const isOpen = open ?? ownOpen;
  const bodyId = useId();
  return (
    <div className={className} data-open={isOpen}>
      <button
        type="button"
        className="disclosure-button"
        aria-expanded={isOpen}
        aria-controls={bodyId}
        onClick={() => {
          setOwnOpen(!isOpen);
          onToggle?.(!isOpen);
        }}
      >
        <ChevronIcon className="chevron" size={14} />
        <span>{summary}</span>
      </button>
      <div id={bodyId} className="disclosure-body" hidden={!isOpen}>
        {children}
      </div>
    </div>
  );
}
