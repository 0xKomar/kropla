import { useEffect, useState } from "react";
import { formatNumber } from "../lib/format";
import { CheckIcon } from "../ui/icons";

/** Steps with the (estimated) second at which each one usually starts. */
export const progressSteps = [
  { label: "Pobieram granice działki", startsAt: 0 },
  { label: "Analizuję ukształtowanie terenu", startsAt: 2 },
  { label: "Sprawdzam pogodę z 10 lat", startsAt: 7 },
  { label: "Szukam miejsc na zbiornik", startsAt: 13 },
  { label: "Przygotowuję raport", startsAt: 19 },
] as const;

export function activeStepAt(elapsedSeconds: number): number {
  let active = 0;
  progressSteps.forEach((step, index) => {
    if (elapsedSeconds >= step.startsAt) active = index;
  });
  return active;
}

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
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, []);
  const elapsed = Math.max(0, (now - startedAt) / 1000);
  const active = activeStepAt(elapsed);

  return (
    <section className="progress" aria-labelledby="progress-title">
      <p className="eyebrow">{parcelLabel}</p>
      <h1 id="progress-title" className="progress-title">
        Przygotowuję raport…
      </h1>
      <p className="muted">
        {elapsed < 35
          ? "Zwykle trwa to 10–30 sekund. Kroki poniżej są orientacyjne."
          : "Trwa to dłużej niż zwykle – źródła danych odpowiadają dziś wolniej. Możesz poczekać albo anulować."}
      </p>
      <ol className="steps">
        {progressSteps.map((step, index) => {
          const state =
            index < active ? "done" : index === active ? "active" : "todo";
          return (
            <li
              key={step.label}
              className={`step step-${state}`}
              aria-current={state === "active" ? "step" : undefined}
            >
              <span className="step-mark" aria-hidden="true">
                {state === "done" ? (
                  <CheckIcon size={14} strokeWidth={2.6} />
                ) : null}
              </span>
              {step.label}
            </li>
          );
        })}
      </ol>
      <p className="visually-hidden" aria-live="polite">
        {progressSteps[active]?.label}
      </p>
      <div className="progress-footer">
        <span className="elapsed" aria-hidden="true">
          {formatNumber(Math.floor(elapsed))} s
        </span>
        <button
          type="button"
          className="button button-secondary"
          onClick={onCancel}
        >
          Anuluj
        </button>
      </div>
    </section>
  );
}
