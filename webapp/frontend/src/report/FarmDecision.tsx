import type { Action, ParcelReport, Risk } from "../api/types";
import { fieldDecision } from "./fieldDecision";
export function FarmDecision({
  report,
  reason,
  onAction,
  onRisk,
}: {
  report: ParcelReport;
  reason: string | null;
  onAction: (action: Action) => void;
  onRisk: (risk: Risk) => void;
}) {
  const decision = fieldDecision(report, reason);
  if (!decision) return null;
  const { action, risk } = decision;
  return (
    <section className="farm-decision">
      <h3>{decision.title}</h3>
      {decision.benefit && <p>{decision.benefit}</p>}
      <p>{decision.step}</p>
      {action && (
        <button
          type="button"
          className="link-button no-print"
          onClick={() => onAction(action)}
        >
          Sprawdź koszty i próg zwrotu
        </button>
      )}
      {risk && !!risk.layer_ids?.length && (
        <button
          type="button"
          className="link-button no-print"
          onClick={() => onRisk(risk)}
        >
          Zobacz miejsce na mapie
        </button>
      )}
    </section>
  );
}
