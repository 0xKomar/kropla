import type { Action, Partner } from "../api/types";
import { partnerKindLabels } from "../lib/format";
import { MapPinIcon } from "../ui/icons";
import { partnerIcons } from "./kindIcons";

interface PartnersProps {
  partners: Partner[];
  actions: Action[];
  onShow: (partner: Partner) => void;
}

export function Partners({ partners, actions, onShow }: PartnersProps) {
  return (
    <ul className="card-list">
      {partners.map((partner) => {
        const related = actions.filter((a) =>
          (partner.action_ids ?? []).includes(a.id),
        );
        return (
          <li key={partner.id} className="card partner">
            <span className="kind-icon" aria-hidden="true">
              {partnerIcons[partner.kind]}
            </span>
            <div className="partner-main">
              <p className="eyebrow">{partnerKindLabels[partner.kind]}</p>
              <h3 className="card-title">{partner.name}</h3>
              <p className="card-text">{partner.reason}</p>
              <div className="card-footer">
                {related.length > 0 ? (
                  <span className="pin-row">
                    {related.map((action) => (
                      <span
                        key={action.id}
                        className={`pin pin-small pin-${action.kind}`}
                        title={action.title}
                      >
                        {action.id}
                      </span>
                    ))}
                  </span>
                ) : null}
                {partner.geometry ? (
                  <button
                    type="button"
                    className="link-button no-print"
                    onClick={() => onShow(partner)}
                  >
                    <MapPinIcon size={15} />
                    {partner.parcel_id ? "Pokaż działkę" : "Pokaż na mapie"}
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
