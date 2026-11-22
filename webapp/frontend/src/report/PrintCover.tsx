import type { ParcelReport } from "../api/types";
import { formatDate, formatHectares } from "../lib/format";
import { fieldDecision } from "./fieldDecision";
import { DropIcon } from "../ui/icons";
import { PrintMap } from "./PrintMap";
import "./printReport.css";

interface Props {
  report: ParcelReport;
  title: string;
  district: string;
  crop: string;
  reason: string | null;
  isDemo: boolean;
  visibleLayers: Record<string, boolean>;
}

export function PrintCover({
  report,
  title,
  district,
  crop,
  reason,
  isDemo,
  visibleLayers,
}: Props) {
  const decision = fieldDecision(report, reason);
  return (
    <section
      hidden
      className="print-only field-cover"
      aria-label="Karta działki"
    >
      <header className="field-mast">
        <strong>
          <DropIcon size={22} />
          Woda na polu
        </strong>
        <span>Raport wodny{isDemo && " · dane przykładowe"}</span>
      </header>
      <h1>{title}</h1>
      {district && <p className="field-district">{district}</p>}
      <dl className="field-metrics">
        <div>
          <dt>Powierzchnia</dt>
          <dd>{formatHectares(report.parcel.area_ha)}</dd>
        </div>
        <div>
          <dt>Uprawa</dt>
          <dd>{crop}</dd>
        </div>
        <div>
          <dt>Data analizy</dt>
          <dd>{formatDate(report.analysis_date)}</dd>
        </div>
      </dl>
      <PrintMap
        report={report}
        visibleLayers={visibleLayers}
        priorityId={decision?.action?.id}
      />
      <div className="field-conclusion">
        <div>
          {decision?.action?.location && (
            <span className="field-location">
              Punkt {decision.action.id} na mapie
            </span>
          )}
          <h2>{decision?.title ?? report.headline}</h2>
          {decision?.benefit && <p>{decision.benefit}</p>}
        </div>
        {decision && (
          <p>
            <strong>Pierwszy krok</strong> {decision.step}
          </p>
        )}
      </div>
      {reason && <p className="field-note">{reason}</p>}
      {report.terrain_mode === "overview" && (
        <p className="field-note">
          Podgląd terenu 5 m. Raport pomija lokalizacje zbiorników, zastawek i
          pasów drzew.
        </p>
      )}
      <p className="field-id">
        Identyfikator{" "}
        {report.parcel.parcel_ids?.length
          ? report.parcel.parcel_ids.join(", ")
          : report.parcel.id}
      </p>
    </section>
  );
}
