import type { Risk, Source } from "../api/types";
import { formatNumber, levelLabels } from "../lib/format";
import { MapPinIcon } from "../ui/icons";
import { riskIcons } from "./kindIcons";
import { Why } from "./Why";

interface RisksProps {
  risks: Risk[];
  sources: Source[];
  visibleLayers: Record<string, boolean>;
  onToggle: (risk: Risk, show: boolean) => void;
}

const levelOrder = { high: 0, medium: 1, low: 2 } as const;

export function Risks({ risks, sources, visibleLayers, onToggle }: RisksProps) {
  const sorted = [...risks].sort(
    (a, b) => levelOrder[a.level] - levelOrder[b.level],
  );
  return (
    <ul className="card-list">
      {sorted.map((risk) => {
        const layerIds = risk.layer_ids ?? [];
        const shown =
          layerIds.length > 0 && layerIds.every((id) => visibleLayers[id]);
        return (
          <li key={risk.id} className="card risk">
            <span className="kind-icon" aria-hidden="true">
              {riskIcons[risk.kind]}
            </span>
            <div className="risk-main">
              <div className="risk-head">
                <h3 className="card-title">{risk.title}</h3>
                <span className={`level level-${risk.level}`}>
                  Zagrożenie {levelLabels[risk.level]}
                </span>
              </div>
              <p className="card-text">
                {risk.text}
                {risk.share_of_parcel_pct != null ? (
                  <span className="muted">
                    {" "}
                    Dotyczy ok.{" "}
                    {formatNumber(Math.max(1, risk.share_of_parcel_pct))}% pola.
                  </span>
                ) : null}
              </p>
              <div className="card-footer">
                <Why why={risk.why} sources={sources} />
                {layerIds.length > 0 ? (
                  <button
                    type="button"
                    className="link-button no-print"
                    aria-pressed={shown}
                    onClick={() => onToggle(risk, !shown)}
                  >
                    <MapPinIcon size={15} />
                    {shown ? "Ukryj na mapie" : "Pokaż na mapie"}
                  </button>
                ) : null}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
