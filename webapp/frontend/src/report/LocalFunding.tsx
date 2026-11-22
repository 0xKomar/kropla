import { useEffect, useId, useMemo, useState } from "react";
import { ApiRequestError } from "../api/client";
import type {
  Action,
  LocalCall,
  LocalCallStatus,
  LocalFunding as LocalFundingData,
} from "../api/types";
import {
  actionKindLabels,
  formatMoneyText,
  formatShortDate,
  formatTimestamp,
  localCallDeadlineLabel,
  localCallLevelLabels,
  localCallTopicLabels,
} from "../lib/format";
import { CheckIcon, ChevronIcon } from "../ui/icons";
import {
  actionsForCall,
  isCurrentCall,
  localCallDomId,
  shownCall,
} from "./callLinks";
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
  return state.data.items.filter(isCurrentCall).length;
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
  analysisDate,
  actions,
  onGoToAction,
}: {
  call: LocalCall;
  referenceYear: number | undefined;
  analysisDate: string | undefined;
  actions: Action[];
  onGoToAction: ((action: Action) => void) | undefined;
}) {
  const href = safeHttpUrl(call.url);
  const shown = shownCall(call);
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
  const money = [call.rate, call.cap]
    .filter((part): part is string => Boolean(part))
    .map(formatMoneyText)
    .join(" · ");
  const related = onGoToAction ? actionsForCall(call, actions) : [];
  return (
    <li
      id={localCallDomId(call)}
      className={`local-call local-call-${shown.status}`}
      tabIndex={-1}
    >
      <div className="local-call-top">
        <span className={`chip local-chip local-chip-${shown.status}`}>
          {localCallDeadlineLabel(shown, analysisDate, referenceYear)}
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
      {money ? <p className="local-call-money">{money}</p> : null}
      {call.eligible ? (
        <p className="local-call-who">Kto: {call.eligible}</p>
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
      {related.length > 0 && onGoToAction ? (
        <div className="local-call-actions">
          <span className="local-call-actions-label">Dotyczy:</span>
          {related.map((action, index) => (
            <button
              key={action.id}
              type="button"
              className="chip local-action-chip"
              onClick={() => onGoToAction(action)}
            >
              {action.id}
              {/* "P1 – Zbiornik, P2, P3": the kind once per run of the same kind. */}
              {related[index - 1]?.kind === action.kind ? (
                <>
                  {" "}
                  <span className="visually-hidden">
                    – {actionKindLabels[action.kind]}
                  </span>
                </>
              ) : (
                ` – ${actionKindLabels[action.kind]}`
              )}
              <span className="visually-hidden">
                , pokaż działanie i miejsce na mapie
              </span>
            </button>
          ))}
        </div>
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

/** Label of the toggle for calls that are over or have no confirmed date. */
function restToggleLabel(rest: LocalCall[], open: boolean): string {
  const closed = rest.some((call) => shownCall(call).status === "closed");
  const undated = rest.some((call) => shownCall(call).status === "unknown");
  const what =
    closed && undated
      ? "zakończone i bez terminu"
      : closed
        ? "zakończone"
        : "nabory bez terminu";
  return `${open ? "Ukryj" : "Pokaż"} ${what} (${rest.length})`;
}

/** Current calls first; past and undated ones behind a toggle (they still print). */
function LocalCallList({
  items,
  referenceYear,
  analysisDate,
  actions,
  onGoToAction,
}: {
  items: LocalCall[];
  referenceYear: number | undefined;
  analysisDate: string | undefined;
  actions: Action[];
  onGoToAction: ((action: Action) => void) | undefined;
}) {
  const [showRest, setShowRest] = useState(false);
  const restId = useId();
  const current = items.filter(isCurrentCall);
  const rest = items.filter((call) => !isCurrentCall(call));
  const item = (call: LocalCall) => (
    <LocalCallItem
      key={call.url + call.title}
      call={call}
      referenceYear={referenceYear}
      analysisDate={analysisDate}
      actions={actions}
      onGoToAction={onGoToAction}
    />
  );
  return (
    <>
      {current.length > 0 ? (
        <ul className="local-call-list" aria-label="Aktualne nabory">
          {current.map(item)}
        </ul>
      ) : (
        <p className="local-funding-empty">
          Teraz nie ma otwartych ani zapowiedzianych naborów.
        </p>
      )}
      {rest.length > 0 ? (
        <>
          <button
            type="button"
            className="link-button local-rest-toggle no-print"
            aria-expanded={showRest}
            aria-controls={restId}
            onClick={() => setShowRest(!showRest)}
          >
            <ChevronIcon className="chevron" size={14} />
            {restToggleLabel(rest, showRest)}
          </button>
          <ul
            id={restId}
            className="local-call-list local-call-rest"
            aria-label="Zakończone i bez terminu"
            hidden={!showRest}
          >
            {rest.map(item)}
          </ul>
        </>
      ) : null}
    </>
  );
}

/** "świętokrzyskie" -> "świętokrzyskim" (every voivodeship name is an adjective in -ie). */
function voivodeshipLocative(name: string): string {
  return name.replace(/ie$/, "im");
}

/** "świętokrzyskie" -> "świętokrzyskiego". */
function voivodeshipGenitive(name: string): string {
  return name.replace(/ie$/, "iego");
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
  analysisDate,
  actions,
  onGoToAction,
}: {
  state: LocalFundingState;
  /** Gmina from the report, used before the search answers. */
  commune: string | null | undefined;
  /** Report date: days left on a call are counted from it. */
  analysisDate?: string;
  /** Actions of the report, linked from calls on the same topic. */
  actions?: Action[];
  onGoToAction?: (action: Action) => void;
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
        Ogłoszenia znalezione automatycznie dla{" "}
        {data.commune ? `gminy ${data.commune} i ` : ""}województwa{" "}
        {voivodeshipGenitive(data.voivodeship)}.
      </p>
      {items.length === 0 ? (
        <p className="local-funding-empty">
          Nie znaleźliśmy ogłoszonych naborów {placeName(data.commune)} i
          województwie {voivodeshipLocative(data.voivodeship)} w ostatnich
          miesiącach.
        </p>
      ) : (
        <LocalCallList
          items={items}
          referenceYear={checkedYear}
          analysisDate={analysisDate}
          actions={actions ?? []}
          onGoToAction={onGoToAction}
        />
      )}
      {data.note ? <p className="local-funding-muted">{data.note}</p> : null}
      <p className="local-funding-footer">
        Ogłoszenia o naborach wniosków {placeName(data.commune)}, w województwie
        i w ARiMR, znalezione automatycznie w internecie. Sprawdź szczegóły w
        źródle – to nie jest obietnica dotacji. Sprawdzono{" "}
        {formatTimestamp(data.checked_at)}.
      </p>
    </div>
  );
}
