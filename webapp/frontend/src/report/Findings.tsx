import type { Finding, Source } from "../api/types";
import { toneLabels } from "../lib/format";
import { MapPinIcon } from "../ui/icons";
import { toneIcons } from "./kindIcons";
import { Why } from "./Why";

interface FindingsProps {
  findings: Finding[];
  sources: Source[];
  onShow: (finding: Finding) => void;
}

export function Findings({ findings, sources, onShow }: FindingsProps) {
  return (
    <ul className="card-list">
      {findings.map((finding) => (
        <li key={finding.id} className={`card finding tone-${finding.tone}`}>
          <div className="finding-head">
            <span
              className="tone-badge"
              role="img"
              aria-label={toneLabels[finding.tone]}
            >
              {toneIcons[finding.tone]}
            </span>
            <h3 className="card-title">{finding.title}</h3>
          </div>
          <p className="card-text">{finding.text}</p>
          <div className="card-footer">
            <Why why={finding.why} sources={sources} />
            {(finding.layer_ids ?? []).length > 0 ? (
              <button
                type="button"
                className="link-button no-print"
                onClick={() => onShow(finding)}
              >
                <MapPinIcon size={15} />
                Pokaż na mapie
              </button>
            ) : null}
          </div>
        </li>
      ))}
    </ul>
  );
}
