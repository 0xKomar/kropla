import { useEffect, useMemo, useState } from "react";
import { ApiRequestError } from "../api/client";
import type {
  LocalCall,
  LocalCallStatus,
  LocalFunding as LocalFundingData,
} from "../api/types";
import {
  formatShortDate,
  formatTimestamp,
  localCallLevelLabels,
  localCallStatusLabel,
  localCallTopicLabels,
} from "../lib/format";
import { CheckIcon } from "../ui/icons";
import { EligibilityChecker, SourceQuote } from "./Eligibility";

/** The live search can take ~20 s on a cold gmina; give up a little later than the backend. */
const LOCAL_FUNDING_TIMEOUT_MS = 40_000;
/**
 * The section appears only when the search is still running after this delay, so "disabled"
 * and cached answers (a few ms) never flash an empty section in and out of the report.
 */
export const LOCAL_FUNDING_REVEAL_MS = 600;

export type LocalFundingState =
  /** `slow`: still searching after the reveal delay, worth showing a placeholder. */
  | { phase: "loading"; slow: boolean }
  | { phase: "loaded"; data: LocalFundingData }
  /** `quiet`: nothing worth telling the farmer (unknown parcel, bad id). */
  | { phase: "failed"; quiet: boolean };

type Loader = (
  parcelId: string,
  signal?: AbortSignal,
  analysisDate?: string,
) => Promise<LocalFundingData>;

/**
 * Loads "Nabory w twojej okolicy" for the parcel once a report is on screen. A new parcel
 * (or none) aborts the previous request, so a late answer never lands on the wrong report.
 */
export function useLocalFunding(
  load: Loader,
  parcelId: string | null,
  analysisDate?: string,
): LocalFundingState | null {
  const [state, setState] = useState<{
    parcelId: string;
    value: LocalFundingState;
  } | null>(null);

  useEffect(() => {
    if (!parcelId) return;
    const controller = new AbortController();
    let cancelled = false;
    const timer = window.setTimeout(
      () => controller.abort(),
      LOCAL_FUNDING_TIMEOUT_MS,
    );
    setState({ parcelId, value: { phase: "loading", slow: false } });
    const reveal = window.setTimeout(() => {
      setState((current) =>
        current?.parcelId === parcelId && current.value.phase === "loading"
          ? { parcelId, value: { phase: "loading", slow: true } }
          : current,
      );
    }, LOCAL_FUNDING_REVEAL_MS);
    load(parcelId, controller.signal, analysisDate)
      .then(
        (data) => {
          if (!cancelled)
            setState({ parcelId, value: { phase: "loaded", data } });
        },
        (error: unknown) => {
          if (cancelled) return;
          const quiet =
            error instanceof ApiRequestError &&
            (error.kind === "not_found" || error.kind === "bad_request");
          setState({ parcelId, value: { phase: "failed", quiet } });
        },
      )
      .finally(() => {
        window.clearTimeout(timer);
        window.clearTimeout(reveal);
      });
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      window.clearTimeout(reveal);
      controller.abort();
    };
  }, [load, parcelId, analysisDate]);

  if (!parcelId) return null;
  if (state?.parcelId !== parcelId) return { phase: "loading", slow: false };
  return state.value;
}

/** True when the section has something to show (it hides when search is off). */
export function hasLocalFundingSection(
  state: LocalFundingState | null | undefined,
): state is LocalFundingState {
  if (!state) return false;
  if (state.phase === "failed") return !state.quiet;
  if (state.phase === "loaded") return state.data.status !== "disabled";
  return state.slow;
}

/** Calls the farmer can still apply for (open or announced). */
export function actionableCallCount(state: LocalFundingState): number {
  if (state.phase !== "loaded" || state.data.status !== "ok") return 0;
  return state.data.items.filter(
    (call) => call.status === "open" || call.status === "upcoming",
  ).length;
}

/** Open while searching or when something is actionable; a list of only past calls starts closed. */
export function localFundingOpensByDefault(state: LocalFundingState): boolean {
  if (state.phase !== "loaded" || state.data.status !== "ok") return true;
  return actionableCallCount(state) > 0;
}

const statusOrder: Record<LocalCallStatus, number> = {
  open: 0,
  upcoming: 1,
  closed: 2,
  unknown: 3,
};

/** Open calls first (nearest deadline first), then upcoming, recently closed, undated. */
export function sortLocalCalls(items: LocalCall[]): LocalCall[] {
  const day = (value: string | null, missing: string) => value ?? missing;
  return [...items].sort((a, b) => {
    const byStatus = statusOrder[a.status] - statusOrder[b.status];
    if (byStatus !== 0) return byStatus;
    if (a.status === "open")
      return day(a.open_to, "9999").localeCompare(day(b.open_to, "9999"));
    if (a.status === "upcoming")
      return day(a.open_from, "9999").localeCompare(day(b.open_from, "9999"));
    if (a.status === "closed")
      return day(b.open_to, "0000").localeCompare(day(a.open_to, "0000"));
    return day(b.published, "0000").localeCompare(day(a.published, "0000"));
  });
}

/** Web pages are untrusted: link only to plain http(s) addresses. */
export function safeHttpUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:"
      ? parsed.href
      : null;
  } catch {
    return null;
  }
}

function LocalCallItem({
  call,
  referenceYear,
}: {
  call: LocalCall;
  referenceYear: number | undefined;
}) {
  const href = safeHttpUrl(call.url);
  // Dates the code could not find on the page are never shown (the backend already drops
  // them; this keeps an old or odd answer from reading "Otwarty do …").
  const shown: LocalCall = call.verified
    ? call
    : { ...call, status: "unknown", open_from: null, open_to: null };
  const target = useMemo(
    () => ({
      kind: "local_call" as const,
      title: call.title,
      url: call.url,
      institution: call.institution,
      topic: call.topic,
    }),
    [call.title, call.url, call.institution, call.topic],
  );
  // Same labels as the catalogue's "Dofinansowanie" cards.
  const terms: [string, string][] = [];
  if (call.rate) terms.push(["Stawka", call.rate]);
  if (call.cap) terms.push(["Limit", call.cap]);
  if (call.eligible) terms.push(["Kto składa", call.eligible]);
  return (
    <li className={`local-call local-call-${shown.status}`}>
      <div className="local-call-top">
        <span className={`chip local-chip local-chip-${shown.status}`}>
          {localCallStatusLabel(shown, referenceYear)}
        </span>
        <span className="local-call-tags">
          <span className="local-level">
            {localCallLevelLabels[call.level]}
          </span>
          <span aria-hidden="true"> · </span>
          <span>{localCallTopicLabels[call.topic]}</span>
        </span>
      </div>
      <p className="local-call-title">{call.title}</p>
      {call.institution ? (
        <p className="local-call-institution">{call.institution}</p>
      ) : null}
      {call.verified ? (
        <div className="local-call-check">
          <p className="local-call-verified">
            <CheckIcon size={14} />
            Termin potwierdzony w treści ogłoszenia
          </p>
          {call.evidence ? (
            <SourceQuote text={call.evidence} summary="Cytat z ogłoszenia" />
          ) : null}
        </div>
      ) : (
        <p className="local-call-unverified">Termin do sprawdzenia w źródle</p>
      )}
      {terms.length > 0 ? (
        <dl className="funding-terms local-call-terms">
          {terms.map(([label, value]) => (
            <div className="funding-term" key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      <p className="funding-source local-call-source">
        {href ? (
          <a href={href} target="_blank" rel="noopener noreferrer">
            Źródło: {call.source_domain}
            <span className="visually-hidden">
              {" "}
              – {call.title} (otwiera się w nowej karcie)
            </span>
          </a>
        ) : (
          <span>Źródło: {call.source_domain}</span>
        )}
        {call.published ? (
          <>
            <span aria-hidden="true"> · </span>
            <span>opublikowano {formatShortDate(call.published)}</span>
          </>
        ) : null}
      </p>
      <EligibilityChecker target={target} />
    </li>
  );
}

/** "świętokrzyskie" -> "świętokrzyskim" (every voivodeship name is an adjective in -ie). */
function voivodeshipLocative(name: string): string {
  return name.replace(/ie$/, "im");
}

function placeName(commune: string): string {
  return commune ? `w gminie ${commune}` : "w okolicy";
}

function liveMessage(state: LocalFundingState, commune: string): string {
  if (state.phase === "loading")
    return `Szukamy aktualnych naborów ${placeName(commune)}…`;
  if (state.phase === "failed" || state.data.status !== "ok")
    return "Nie udało się sprawdzić naborów w okolicy.";
  const count = state.data.items.length;
  if (count === 0) return "Nie znaleźliśmy naborów w okolicy.";
  return `Znalezione nabory: ${count}.`;
}

/** Body of the "Nabory w twojej okolicy" section. */
export function LocalFunding({
  state,
  commune,
}: {
  state: LocalFundingState;
  /** Gmina from the report, used before the search answers. */
  commune: string | null | undefined;
}) {
  const place =
    state.phase === "loaded" && state.data.commune
      ? state.data.commune
      : (commune ?? "");
  // One live region for every phase, so screen readers hear the result after the wait.
  const live = (
    <p className="visually-hidden" role="status">
      {liveMessage(state, place)}
    </p>
  );

  if (state.phase === "loading") {
    return (
      <div className="local-funding local-loading" aria-busy="true">
        {live}
        <p className="local-funding-lead" aria-hidden="true">
          Szukamy aktualnych naborów {placeName(place)}…
        </p>
        <div className="local-skeleton no-print" aria-hidden="true">
          <span />
          <span />
        </div>
      </div>
    );
  }

  if (state.phase === "failed" || state.data.status !== "ok") {
    const note =
      state.phase === "loaded" && state.data.note
        ? state.data.note
        : "Nie udało się teraz sprawdzić naborów w okolicy. Spróbuj później.";
    return (
      <div className="local-funding">
        {live}
        <p className="local-funding-muted">{note}</p>
      </div>
    );
  }

  const { data } = state;
  const items = sortLocalCalls(data.items);
  const checkedYear = Number(data.checked_at.slice(0, 4)) || undefined;
  return (
    <div className="local-funding">
      {live}
      <p className="local-funding-lead">
        Ogłoszenia o naborach wniosków {placeName(data.commune)}, w województwie
        i w ARiMR, znalezione automatycznie w internecie. Sprawdź szczegóły w
        źródle – to nie jest obietnica dotacji.
      </p>
      {items.length === 0 ? (
        <p className="local-funding-empty">
          Nie znaleźliśmy ogłoszonych naborów {placeName(data.commune)} i
          województwie {voivodeshipLocative(data.voivodeship)} w ostatnich
          miesiącach.
        </p>
      ) : (
        <ul className="local-call-list" aria-label="Znalezione nabory">
          {items.map((call) => (
            <LocalCallItem
              key={call.url + call.title}
              call={call}
              referenceYear={checkedYear}
            />
          ))}
        </ul>
      )}
      {data.note ? <p className="local-funding-muted">{data.note}</p> : null}
      <p className="local-funding-footer">
        Sprawdzono {formatTimestamp(data.checked_at)}.
      </p>
    </div>
  );
}
