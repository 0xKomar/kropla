import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { ApiRequestError, type ApiService } from "../api/client";
import type {
  Action,
  CriterionStatus,
  EligibilityCheck,
  EligibilityCriterion,
  EligibilityFacts,
  EligibilityRequest,
  EligibilityTarget,
  ParcelReport,
} from "../api/types";
import { formatTimestamp } from "../lib/format";
import { CheckIcon, CloseIcon, PersonIcon } from "../ui/icons";
import { Disclosure } from "../ui/controls";
import { sourceHost } from "./FundingList";
import { safeHttpUrl } from "./LocalFunding";

/** The backend asks the client to poll about every 3 s while the agent works. */
export const ELIGIBILITY_POLL_MS = 3_000;
/** The backend gives up after 3 min; stop polling a little later. */
export const ELIGIBILITY_TIMEOUT_MS = 4 * 60_000;
/** Network blips tolerated in a row before the check is reported as failed. */
const MAX_POLL_ERRORS = 3;

const FAILED_MESSAGE =
  "Nie udało się teraz sprawdzić warunków. Spróbuj ponownie za chwilę.";
const TIMEOUT_MESSAGE =
  "Sprawdzanie trwa zbyt długo. Spróbuj ponownie za chwilę albo zajrzyj do źródła.";
const DISABLED_MESSAGE = "Sprawdzanie warunków jest teraz wyłączone.";

/** The daily limit cannot be retried today; other server failures can, after a moment. */
function serverFailure(note: string | null): EligibilityState {
  return {
    phase: "failed",
    message: note ?? FAILED_MESSAGE,
    retry: !note || !/limit/i.test(note),
  };
}

export interface EligibilityApi {
  start: ApiService["startEligibility"];
  poll: ApiService["eligibility"];
}

/** What every check on one report shares: the parcel, the analysis date and its facts. */
export interface EligibilityEnv {
  api: EligibilityApi;
  parcelId: string;
  analysisDate: string;
  facts: EligibilityFacts;
  /** No Exa key on the server: buttons are hidden. */
  disabled: boolean;
  onDisabled: () => void;
}

export const EligibilityContext = createContext<EligibilityEnv | null>(null);

export type EligibilityState =
  | { phase: "idle" }
  | { phase: "running"; criteria: EligibilityCriterion[] }
  | { phase: "done"; check: EligibilityCheck }
  | { phase: "failed"; message: string; retry: boolean }
  | { phase: "disabled"; message: string };

/**
 * Starts a check for `request` and polls it until it finishes. A new request (or none)
 * aborts the previous one, so a late answer never lands on another parcel or date.
 */
export function useEligibilityCheck(
  api: EligibilityApi | null,
  request: EligibilityRequest | null,
  attempt = 0,
  onDisabled?: () => void,
): EligibilityState {
  const key = api && request ? `${attempt}|${JSON.stringify(request)}` : null;
  const [state, setState] = useState<{
    key: string;
    value: EligibilityState;
  } | null>(null);
  const disabledRef = useRef(onDisabled);
  disabledRef.current = onDisabled;

  useEffect(() => {
    if (!api || !key) return;
    const body = JSON.parse(
      key.slice(key.indexOf("|") + 1),
    ) as EligibilityRequest;
    const controller = new AbortController();
    const { signal } = controller;
    const startedAt = Date.now();
    let timer: number | undefined;
    let errors = 0;
    const set = (value: EligibilityState) => {
      if (!signal.aborted) setState({ key, value });
    };
    const disable = (note: string | null) => {
      set({ phase: "disabled", message: note ?? DISABLED_MESSAGE });
      if (!signal.aborted) disabledRef.current?.();
    };
    const schedule = (runId: string) => {
      timer = window.setTimeout(() => void poll(runId), ELIGIBILITY_POLL_MS);
    };
    const poll = async (runId: string) => {
      if (Date.now() - startedAt > ELIGIBILITY_TIMEOUT_MS) {
        set({ phase: "failed", message: TIMEOUT_MESSAGE, retry: true });
        return;
      }
      try {
        const check = await api.poll(runId, signal);
        errors = 0;
        if (check.status === "running") {
          set({ phase: "running", criteria: check.criteria });
          schedule(runId);
        } else if (check.status === "completed") set({ phase: "done", check });
        else if (check.status === "disabled") disable(check.note);
        else set(serverFailure(check.note));
      } catch (error) {
        if (signal.aborted) return;
        const transient =
          error instanceof ApiRequestError &&
          (error.kind === "network" || error.kind === "unavailable");
        errors += 1;
        if (transient && errors < MAX_POLL_ERRORS) schedule(runId);
        else set({ phase: "failed", message: FAILED_MESSAGE, retry: true });
      }
    };

    setState({ key, value: { phase: "running", criteria: [] } });
    api.start(body, signal).then(
      (start) => {
        if (signal.aborted) return;
        if (start.status === "running") {
          set({ phase: "running", criteria: start.criteria_preview });
          schedule(start.run_id);
        } else if (start.status === "completed") void poll(start.run_id);
        else if (start.status === "disabled") disable(start.note);
        else set(serverFailure(start.note));
      },
      () => set({ phase: "failed", message: FAILED_MESSAGE, retry: true }),
    );
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [api, key]);

  if (!key) return { phase: "idle" };
  if (state?.key !== key) return { phase: "running", criteria: [] };
  return state.value;
}

/* ------------------------------------------------------------------ facts from the report */

/** "ok. 1 200 m²" -> 1200; null when the value has no number. */
export function factNumber(value: string): number | null {
  const match = /\d[\d\s  ]*(?:,\d+)?/.exec(value);
  if (!match) return null;
  const number = Number(match[0].replace(/[\s  ]/g, "").replace(",", "."));
  return Number.isFinite(number) ? number : null;
}

function actionFact(action: Action, prefix: string): number | null {
  const fact = action.why.facts.find((item) => item.label.startsWith(prefix));
  return fact ? factNumber(fact.value) : null;
}

/**
 * Natura 2000 status as the funding catalogue worded it (`funding.py`): true or false when a
 * reason says so, null when the report did not check it.
 */
export function naturaStatus(report: ParcelReport): boolean | null {
  const texts = report.actions.flatMap((action) =>
    (action.funding ?? []).flatMap((item) => [
      item.reason,
      ...(item.conditions ?? []),
    ]),
  );
  if (texts.some((text) => /leży w obszarze Natura 2000/i.test(text)))
    return true;
  if (texts.some((text) => /poza obszar\w* Natura 2000/i.test(text)))
    return false;
  return null;
}

/** Parcel facts every check sends; gmina and voivodeship come from the parcel lookup. */
export function reportFacts(
  report: ParcelReport,
  cropLabel: string,
): EligibilityFacts {
  return {
    area_ha: report.parcel.area_ha,
    crop: cropLabel,
    natura2000: naturaStatus(report),
  };
}

/** Facts of the action a catalogue subsidy would pay for. */
export function actionFacts(action: Action): EligibilityFacts {
  const facts: EligibilityFacts = { action_kind: action.kind };
  if (action.kind === "pond") {
    const area = actionFact(action, "Powierzchnia wody");
    if (area != null) facts.pond_area_m2 = area;
  }
  if (action.kind === "windbreak") {
    const length = actionFact(action, "Długość pasa");
    if (length != null) facts.windbreak_length_m = length;
  }
  return facts;
}

/* ------------------------------------------------------------------ view */

export const criterionStatusLabels: Record<CriterionStatus, string> = {
  met: "Spełnione",
  not_met: "Niespełnione",
  unknown: "Nie wiadomo",
  needs_farmer: "Pytanie do ciebie",
};

function StatusIcon({ status }: { status: CriterionStatus }) {
  if (status === "met") return <CheckIcon size={14} />;
  if (status === "not_met") return <CloseIcon size={14} />;
  if (status === "needs_farmer") return <PersonIcon size={14} />;
  return (
    <span className="criterion-unknown-mark" aria-hidden="true">
      ?
    </span>
  );
}

/** Web text is untrusted: a quote is plain text, its link only a plain http(s) address. */
export function SourceQuote({
  text,
  url,
  summary,
  defaultOpen = false,
}: {
  text: string;
  url?: string | null;
  summary: string;
  defaultOpen?: boolean;
}) {
  const href = url ? safeHttpUrl(url) : null;
  return (
    <Disclosure
      summary={summary}
      className="disclosure source-quote"
      defaultOpen={defaultOpen}
    >
      <blockquote className="quote">
        <p>„{text}”</p>
        {href ? (
          <p className="quote-source">
            <a href={href} target="_blank" rel="noopener noreferrer">
              Źródło: {sourceHost(href)}
              <span className="visually-hidden">
                {" "}
                (otwiera się w nowej karcie)
              </span>
            </a>
          </p>
        ) : null}
      </blockquote>
    </Disclosure>
  );
}

function CriterionItem({ item }: { item: EligibilityCriterion }) {
  // An unverified answer never shows a quote, whatever the server sent.
  const quote = item.verified && item.evidence ? item.evidence : null;
  return (
    <li className={`criterion criterion-${item.status}`}>
      <span className="criterion-icon">
        <StatusIcon status={item.status} />
      </span>
      <div className="criterion-body">
        <p className="criterion-head">
          <span className="criterion-status">
            {criterionStatusLabels[item.status]}
          </span>
          <span aria-hidden="true"> · </span>
          <span className="criterion-label">{item.label}</span>
        </p>
        {item.detail ? <p className="criterion-detail">{item.detail}</p> : null}
        {item.status === "needs_farmer" && item.farmer_question ? (
          <p className="criterion-question">{item.farmer_question}</p>
        ) : null}
        {quote ? (
          <SourceQuote
            text={quote}
            url={item.source_url}
            summary="Cytat ze źródła"
            // A question refers to the condition in the quote, so keep it in view.
            defaultOpen={item.status === "needs_farmer"}
          />
        ) : null}
      </div>
    </li>
  );
}

/** The backend note without the disclaimer sentence the footer already says. */
function noteWithoutDisclaimer(note: string | null): string | null {
  if (!note) return null;
  const rest = note
    .split(/(?<=\.)\s+/)
    .filter((sentence) => !/nie jest decyzj/i.test(sentence))
    .join(" ")
    .trim();
  return rest || null;
}

function checkedDay(timestamp: string): string {
  return formatTimestamp(timestamp).split(",")[0] ?? timestamp;
}

export function EligibilityResult({ check }: { check: EligibilityCheck }) {
  const note = noteWithoutDisclaimer(check.note);
  return (
    <>
      {check.summary ? (
        <p className="eligibility-summary">{check.summary}</p>
      ) : null}
      <ul className="criteria-list" aria-label="Warunki naboru">
        {check.criteria.map((item) => (
          <CriterionItem key={item.key} item={item} />
        ))}
      </ul>
      {check.dropped > 0 ? (
        <p className="eligibility-muted">
          Pominęliśmy odpowiedzi bez potwierdzenia w źródle: {check.dropped}.
        </p>
      ) : null}
      {note ? <p className="eligibility-muted">{note}</p> : null}
      <p className="eligibility-footer">
        Sprawdzone automatycznie {checkedDay(check.checked_at)}. To nie jest
        decyzja o dotacji.
      </p>
    </>
  );
}

function Panel({
  children,
  busy,
  printable,
}: {
  children: ReactNode;
  busy?: boolean;
  /** Only a finished checklist belongs on paper. */
  printable?: boolean;
}) {
  return (
    <section
      className={printable ? "eligibility" : "eligibility no-print"}
      aria-label="Czy działka spełnia warunki"
      aria-busy={busy || undefined}
    >
      {children}
    </section>
  );
}

export const RUNNING_MESSAGE =
  "Czytamy ogłoszenie i sprawdzamy warunki. Zwykle trwa to od pół minuty do 2 minut. Możesz w tym czasie czytać raport.";
const SLOW_AFTER_S = 90;

/** Elapsed time while the check runs; outside the status region so it is not announced. */
function Elapsed() {
  const [startedAt] = useState(() => Date.now());
  const [now, setNow] = useState(startedAt);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5_000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = Math.floor((now - startedAt) / 1000);
  if (seconds < 5) return null;
  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  return (
    <p className="eligibility-muted" aria-hidden="true">
      Trwa już {clock}.
      {seconds >= SLOW_AFTER_S
        ? " Jeszcze chwila: to długie ogłoszenie."
        : null}
    </p>
  );
}

/**
 * "Sprawdź, czy moja działka spełnia warunki": starts the Exa check for one call or
 * catalogue programme and shows the checklist. Hidden when checks are off or there is no
 * report context.
 */
export function EligibilityChecker({
  target,
  facts,
}: {
  target: EligibilityTarget;
  /** Facts of the action the money would pay for, merged over the report's facts. */
  facts?: EligibilityFacts;
}) {
  const env = useContext(EligibilityContext);
  const scope = env ? `${env.parcelId}|${env.analysisDate}` : null;
  const [run, setRun] = useState<{ scope: string; attempt: number } | null>(
    null,
  );
  const started = run !== null && run.scope === scope;
  const request = useMemo<EligibilityRequest | null>(
    () =>
      env && started
        ? {
            parcel_id: env.parcelId,
            date: env.analysisDate,
            target: { ...target, title: target.title.slice(0, 300) },
            facts: { ...env.facts, ...facts },
          }
        : null,
    [env, started, target, facts],
  );
  const state = useEligibilityCheck(
    env?.api ?? null,
    request,
    run?.attempt ?? 0,
    env?.onDisabled,
  );

  if (!env || !scope || !safeHttpUrl(target.url)) return null;
  if (!started || state.phase === "idle") {
    if (env.disabled) return null;
    return (
      <p className="eligibility-start no-print">
        <button
          type="button"
          className="link-button"
          onClick={() => setRun({ scope, attempt: 0 })}
        >
          <CheckIcon size={15} />
          Sprawdź, czy moja działka spełnia warunki
        </button>
      </p>
    );
  }

  if (state.phase === "running") {
    return (
      <Panel busy>
        <p className="eligibility-progress" role="status">
          <span className="spinner" aria-hidden="true" />
          <span>{RUNNING_MESSAGE}</span>
        </p>
        <Elapsed />
        {state.criteria.length > 0 ? (
          <ul
            className="criteria-list criteria-pending"
            aria-label="Sprawdzane warunki"
          >
            {state.criteria.map((item) => (
              <li key={item.key} className="criterion criterion-pending">
                <span className="criterion-icon" aria-hidden="true" />
                <span className="criterion-label">{item.label}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </Panel>
    );
  }

  if (state.phase === "done") {
    return (
      <Panel printable>
        <p className="visually-hidden" role="status">
          Sprawdzanie warunków zakończone.
        </p>
        <EligibilityResult check={state.check} />
      </Panel>
    );
  }

  return (
    <Panel>
      <p className="eligibility-muted" role="status">
        {state.message}
      </p>
      {state.phase === "failed" && state.retry ? (
        <button
          type="button"
          className="link-button no-print"
          onClick={() => setRun({ scope, attempt: (run?.attempt ?? 0) + 1 })}
        >
          Spróbuj ponownie
        </button>
      ) : null}
    </Panel>
  );
}
