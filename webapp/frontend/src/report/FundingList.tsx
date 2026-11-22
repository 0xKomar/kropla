import { useContext, useMemo } from "react";
import type { Action, EligibilityFacts, Funding } from "../api/types";
import {
  estimatePeriodLabels,
  formatDate,
  formatPln,
  fundingStatusLabels,
  pluralize,
} from "../lib/format";
import { Disclosure } from "../ui/controls";
import { CallLinksContext } from "./callLinks";
import { EligibilityChecker } from "./Eligibility";

/** "gov.pl" from a source URL, for a short, readable link label. */
export function sourceHost(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function FundingItem({
  item,
  facts,
}: {
  item: Funding;
  facts?: EligibilityFacts | undefined;
}) {
  const target = useMemo(
    () => ({
      kind: "catalogue" as const,
      title: item.title,
      url: item.source_url,
      program: item.program,
    }),
    [item.title, item.source_url, item.program],
  );
  const conditions = item.conditions ?? [];
  const terms: [string, string][] = [];
  // Terms of an "unavailable" item belong to a different investment (e.g. a closed tank),
  // so next to this action they would read as money for it. The reason explains instead.
  if (item.status !== "unavailable") {
    if (item.rate) terms.push(["Stawka", item.rate]);
    if (item.cap) terms.push(["Limit", item.cap]);
    if (item.applicant) terms.push(["Kto składa", item.applicant]);
  }
  return (
    <li className={`funding-item funding-${item.status}`}>
      <div className="funding-top">
        <span className={`chip funding-chip funding-chip-${item.status}`}>
          {fundingStatusLabels[item.status]}
        </span>
        <span
          className="funding-program"
          title="Nazwa lub kod programu, np. w Planie Strategicznym WPR (PS WPR)"
        >
          {item.program}
        </span>
      </div>
      <p className="funding-title">{item.title}</p>
      {item.estimate_pln != null && item.status !== "unavailable" ? (
        <div className="funding-estimate">
          <p className="funding-amount">
            ok. {formatPln(item.estimate_pln)}
            {item.estimate_period
              ? ` ${estimatePeriodLabels[item.estimate_period]}`
              : null}
            <span className="funding-amount-label"> – nasz szacunek</span>
          </p>
        </div>
      ) : null}
      <p className="funding-reason">{item.reason}</p>
      {item.estimate_note && item.estimate_pln != null ? (
        <p className="funding-note">{item.estimate_note}</p>
      ) : null}
      {terms.length > 0 ? (
        <dl className="funding-terms">
          {terms.map(([label, value]) => (
            <div className="funding-term" key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {conditions.length > 0 ? (
        <Disclosure
          summary={`Warunki (${conditions.length})`}
          className="disclosure funding-conditions"
        >
          <ul className="funding-condition-list">
            {conditions.map((condition) => (
              <li key={condition}>{condition}</li>
            ))}
          </ul>
        </Disclosure>
      ) : null}
      <p className="funding-source">
        <a href={item.source_url} target="_blank" rel="noopener noreferrer">
          Źródło: {sourceHost(item.source_url)}
          <span className="visually-hidden">
            {" "}
            – {item.program} (otwiera się w nowej karcie)
          </span>
        </a>
        <span aria-hidden="true"> · </span>
        <span>stan na {formatDate(item.as_of)}</span>
      </p>
      {item.status !== "unavailable" ? (
        <EligibilityChecker target={target} {...(facts ? { facts } : {})} />
      ) : null}
    </li>
  );
}

/** "Dofinansowanie" block for one action: what may pay for it and how sure we are. */
export function FundingList({
  funding,
  actionId,
  eligibilityFacts,
}: {
  funding: Funding[];
  actionId: string;
  /** Facts of this action for "Sprawdź, czy moja działka spełnia warunki". */
  eligibilityFacts?: EligibilityFacts;
}) {
  const headingId = `funding-${actionId}`;
  const callLinks = useContext(CallLinksContext);
  // The most urgent matching call only: one line, the rest are in "Nabory w twojej okolicy".
  const localCall = callLinks?.byAction.get(actionId)?.[0];
  return (
    <section className="funding" aria-labelledby={headingId}>
      <h4 id={headingId} className="funding-heading">
        Dofinansowanie
      </h4>
      {localCall && callLinks ? (
        <p className="funding-local-call">
          <span className="funding-local-call-label">
            Aktualny nabór w okolicy:
          </span>{" "}
          <button
            type="button"
            className="funding-local-call-link"
            onClick={() => callLinks.onGoToCall(localCall.domId)}
          >
            {localCall.title}
          </button>{" "}
          <span className="funding-local-call-date">({localCall.label})</span>
        </p>
      ) : null}
      {funding.length === 0 ? (
        <p className="funding-empty">
          W naszym przeglądzie programów nie znaleźliśmy dofinansowania do tego
          działania.
        </p>
      ) : null}
      <ul className="funding-list" hidden={funding.length === 0}>
        {funding.map((item) => (
          <FundingItem
            key={`${item.program}-${item.title}`}
            item={item}
            facts={eligibilityFacts}
          />
        ))}
      </ul>
    </section>
  );
}

/**
 * Sum of "likely" estimates over the whole programme period, the same rule as the backend's
 * `funding.total_estimate()`: yearly amounts are left out so one-off and per-year money never mix.
 */
export function fundingTotal(actions: Action[]): number {
  return actions
    .flatMap((action) => action.funding ?? [])
    .filter(
      (item) => item.status === "likely" && item.estimate_period !== "per_year",
    )
    .reduce((sum, item) => sum + (item.estimate_pln ?? 0), 0);
}

/** One-line overview above the actions: which may get funding and a rough total. */
export function FundingSummary({ actions }: { actions: Action[] }) {
  const likelyActions = actions.filter((action) =>
    (action.funding ?? []).some((item) => item.status === "likely"),
  );
  const count = likelyActions.length;
  if (count === 0) return null;
  const total = fundingTotal(actions);
  const names = likelyActions
    .map((action) => `${action.title} (${action.id})`)
    .join(", ");
  return (
    <p className="funding-summary">
      <span className="funding-summary-count">
        {count} {pluralize(count, "działanie", "działania", "działań")}{" "}
        prawdopodobnie z dofinansowaniem: {names}
      </span>
      {total > 0 ? (
        <span>
          {" "}
          · razem ok. <strong>{formatPln(total)}</strong> łącznie
          <span className="funding-summary-hint">
            {" "}
            (orientacyjnie, nie obietnica)
          </span>
        </span>
      ) : null}
    </p>
  );
}
