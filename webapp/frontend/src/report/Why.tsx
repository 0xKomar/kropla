import type { Explanation, Source } from "../api/types";
import { sourceNames } from "../lib/format";
import { Disclosure } from "../ui/controls";

interface WhyProps {
  why: Explanation;
  description?: string;
  sources: Source[];
}

/** "Skąd to wiemy?": the numbers behind a conclusion, collapsed by default. */
export function Why({ why, sources, description }: WhyProps) {
  const names = sourceNames(why.source_ids, sources);
  return (
    <Disclosure summary="Skąd to wiemy?" className="disclosure why">
      {description && <p>{description}</p>}
      <p className="why-summary">{why.summary}</p>
      {why.facts.length > 0 ? (
        <dl className="facts">
          {why.facts.map((fact) => (
            <div className="fact" key={fact.label}>
              <dt>{fact.label}</dt>
              <dd>{fact.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      <p className="why-method">{why.method}</p>
      {names.length > 0 ? (
        <p className="why-sources">Dane: {names.join(" · ")}</p>
      ) : null}
    </Disclosure>
  );
}
