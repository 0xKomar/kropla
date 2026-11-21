import { type ReactNode, useId } from "react";
import { ChevronIcon } from "../ui/icons";

interface SectionProps {
  id: string;
  title: string;
  icon?: ReactNode;
  count?: number;
  open: boolean;
  onToggle: (open: boolean) => void;
  children: ReactNode;
}

/** A collapsible report section with a large hit-target header. */
export function Section({
  id,
  title,
  icon,
  count,
  open,
  onToggle,
  children,
}: SectionProps) {
  const bodyId = useId();
  return (
    <section className="section" id={id} aria-labelledby={`${id}-title`}>
      <h2 className="section-heading" id={`${id}-title`}>
        <button
          type="button"
          className="section-button"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={() => onToggle(!open)}
        >
          {icon ? <span className="section-icon">{icon}</span> : null}
          <span className="section-title">{title}</span>
          {count !== undefined ? (
            <span className="section-count">{count}</span>
          ) : null}
          <ChevronIcon className="chevron" size={16} />
        </button>
      </h2>
      <div id={bodyId} className="section-body" hidden={!open}>
        {children}
      </div>
    </section>
  );
}
