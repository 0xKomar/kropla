import { formatPln, pluralize } from "../lib/format";

/**
 * One line under the main decision: a rough subsidy total and how many local calls are open
 * (or, when none is, announced). Each part jumps to its section; parts that are zero are left out.
 */
export function FundingHint({
  total,
  openCalls,
  upcomingCalls,
  onTotal,
  onCalls,
}: {
  /** Sum of "likely" estimates, as in the actions' summary. */
  total: number;
  openCalls: number;
  upcomingCalls: number;
  onTotal: () => void;
  onCalls: () => void;
}) {
  const parts: { key: string; text: string; onClick: () => void }[] = [];
  if (total > 0)
    parts.push({
      key: "total",
      text: `ok. ${formatPln(total)}`,
      onClick: onTotal,
    });
  if (openCalls > 0)
    parts.push({
      key: "open",
      text: `${openCalls} ${pluralize(openCalls, "otwarty nabór", "otwarte nabory", "otwartych naborów")} w okolicy`,
      onClick: onCalls,
    });
  // Announced calls only when nothing is open: the line stays short.
  else if (upcomingCalls > 0)
    parts.push({
      key: "upcoming",
      text: `${upcomingCalls} ${pluralize(upcomingCalls, "zapowiedziany nabór", "zapowiedziane nabory", "zapowiedzianych naborów")} w okolicy`,
      onClick: onCalls,
    });
  if (parts.length === 0) return null;
  return (
    <p className="funding-hint">
      <span className="funding-hint-label">Możliwe dofinansowanie:</span>{" "}
      {parts.map((part, index) => (
        <span key={part.key}>
          {index > 0 ? <span aria-hidden="true"> · </span> : null}
          <button
            type="button"
            className="funding-hint-link"
            onClick={part.onClick}
          >
            {part.text}
          </button>
        </span>
      ))}
    </p>
  );
}
