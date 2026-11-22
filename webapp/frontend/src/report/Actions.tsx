import type { ReactNode } from "react";
import type { Action, Partner, Source } from "../api/types";
import { effortDots, effortLabels } from "../lib/format";
import { ChevronIcon, MapPinIcon } from "../ui/icons";
import { BreakEven } from "./BreakEven";
import { actionFacts } from "./Eligibility";
import { FundingList, FundingSummary } from "./FundingList";
import { NearbyContractors } from "./NearbyContractors";
import { Why } from "./Why";

interface ActionsProps {
  actions: Action[];
  partners: Partner[];
  sources: Source[];
  expandedId: string | null;
  onExpand: (id: string | null) => void;
  planControl?: ((action: Action) => ReactNode) | undefined;
  onShow: (action: Action) => void;
}

function EffortMeter({ effort }: { effort: Action["effort"] }) {
  const filled = effortDots[effort];
  return (
    <span className="effort">
      <span className="effort-dots" aria-hidden="true">
        {[1, 2, 3].map((dot) => (
          <span key={dot} className={dot <= filled ? "dot is-on" : "dot"} />
        ))}
      </span>
      {effortLabels[effort]}
    </span>
  );
}

export function Actions({
  actions,
  partners,
  sources,
  expandedId,
  onExpand,
  onShow,
  planControl,
}: ActionsProps) {
  const sorted = [...actions].sort((a, b) => a.priority - b.priority);
  return (
    <>
      <ol className="card-list">
        {sorted.map((action) => {
          const open = action.id === expandedId;
          const permits = action.permits ?? [];
          // Short permit names read well as chips; full sentences need a list.
          const shortPermits = permits.every((permit) => permit.length <= 40);
          const people = (action.partner_ids ?? []).flatMap((id) => {
            const partner = partners.find((p) => p.id === id);
            return partner ? [partner.name] : [];
          });
          const bodyId = `action-body-${action.id}`;
          return (
            <li
              key={action.id}
              id={`action-${action.id}`}
              className="card action"
              data-open={open}
            >
              <button
                type="button"
                className="action-head"
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={() => onExpand(open ? null : action.id)}
              >
                <span className={`pin pin-${action.kind}`}>{action.id}</span>
                <span className="action-summary">
                  <span className="card-title">{action.title}</span>
                  <span className="action-benefit">{action.benefit}</span>
                  <EffortMeter effort={action.effort} />
                </span>
                <ChevronIcon className="chevron" size={16} />
              </button>
              {planControl?.(action)}
              <div id={bodyId} className="action-body" hidden={!open}>
                <p className="action-where">
                  <MapPinIcon size={15} />
                  <span>{action.where}</span>
                </p>
                <div className="action-meta">
                  {permits.length === 0 ? (
                    <span className="chip chip-good">Bez pozwoleń</span>
                  ) : shortPermits ? (
                    permits.map((permit) => (
                      <span key={permit} className="chip">
                        {permit}
                      </span>
                    ))
                  ) : null}
                </div>
                {permits.length > 0 && !shortPermits ? (
                  <ul className="permits" aria-label="Formalności">
                    {permits.map((permit) => (
                      <li key={permit}>{permit}</li>
                    ))}
                  </ul>
                ) : null}
                {people.length > 0 ? (
                  <p className="action-people">
                    Porozmawiaj z: {people.join(", ")}
                  </p>
                ) : null}
                <BreakEven />
                <FundingList
                  funding={action.funding ?? []}
                  actionId={action.id}
                  eligibilityFacts={actionFacts(action)}
                />
                <NearbyContractors kind={action.kind} />
                <div className="card-footer">
                  <Why why={action.why} sources={sources} />
                  {action.location || (action.layer_ids ?? []).length > 0 ? (
                    <button
                      type="button"
                      className="link-button no-print"
                      onClick={() => onShow(action)}
                    >
                      <MapPinIcon size={15} />
                      Pokaż na mapie
                    </button>
                  ) : null}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
      <FundingSummary actions={sorted} />
    </>
  );
}
