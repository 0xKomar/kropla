import { useEffect, useState } from "react";
import { formatNumber } from "../lib/format";

interface ProgressStepsProps {
  parcelLabel: string;
  startedAt: number;
  onCancel: () => void;
}

export function ProgressSteps({
  parcelLabel,
  startedAt,
  onCancel,
}: ProgressStepsProps) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const elapsed = Math.max(0, Math.floor((now - startedAt) / 1000));

  return (
    <section className="progress" aria-labelledby="progress-title">
      <p className="eyebrow">{parcelLabel}</p>
      <h2 id="progress-title" className="progress-title">
        Przygotowuję raport
      </h2>
      <p className="muted">
        Analizuję teren w siatce 1 m. Pełny raport pojawi się automatycznie.
      </p>
      <div className="progress-footer">
        <span className="elapsed" aria-hidden="true">
          {formatNumber(elapsed)} s
        </span>
        <button
          type="button"
          className="button button-secondary"
          onClick={onCancel}
        >
          Przerwij oczekiwanie
        </button>
      </div>
    </section>
  );
}
