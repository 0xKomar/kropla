import type { ParcelReport } from "../api/types";
import { formatSeconds } from "../lib/format";

interface SourcesSectionProps {
  report: ParcelReport;
}

const generatedFormat = new Intl.DateTimeFormat("pl-PL", {
  dateStyle: "long",
  timeStyle: "short",
});

export function SourcesSection({ report }: SourcesSectionProps) {
  const generated = new Date(report.generated_at);
  return (
    <div className="sources">
      <ul className="source-list">
        {report.sources.map((source) => (
          <li key={source.id} className="source">
            <a href={source.url} target="_blank" rel="noreferrer">
              {source.name}
            </a>
            <span className="source-meta">
              {source.provider} · {source.data_date}
            </span>
            <span className="source-use">{source.used_for}</span>
          </li>
        ))}
      </ul>
      {report.limitations.length > 0 ? (
        <>
          <h3 className="subheading">Ograniczenia</h3>
          <ul className="limitations">
            {report.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="small-print">
        Raport przygotowany
        {Number.isNaN(generated.getTime())
          ? ""
          : ` ${generatedFormat.format(generated)}`}{" "}
        w {formatSeconds(report.compute_seconds)}. Wyniki są szacunkiem na
        podstawie publicznych danych – przed inwestycją skonsultuj je z doradcą.
      </p>
    </div>
  );
}
