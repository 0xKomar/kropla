import { createContext, useContext, useEffect, useId, useState } from "react";
import type { ApiService } from "../api/client";
import type {
  Action,
  Advisor,
  ContractorKind,
  Firm,
  NearbyContractors as NearbyContractorsData,
} from "../api/types";
import { formatTimestamp } from "../lib/format";
import { ChevronIcon } from "../ui/icons";
import { SourceQuote } from "./Eligibility";
import { safeHttpUrl } from "./LocalFunding";

/** A cold powiat takes up to ~20 s on the backend; give up a little later. */
export const CONTRACTORS_TIMEOUT_MS = 40_000;

export const DISCLAIMER =
  "Lista do porównania, nie rekomendacja. Poproś 2–3 firmy o wycenę.";

/** What every action card on one report shares: the loader and the parcel. */
export interface ContractorsEnv {
  load: ApiService["contractors"];
  parcelId: string;
}

export const ContractorsContext = createContext<ContractorsEnv | null>(null);

/** Report actions that a firm can carry out; soil care and depressions have none. */
export function contractorKind(kind: Action["kind"]): ContractorKind | null {
  return kind === "pond" ||
    kind === "weir" ||
    kind === "drainage" ||
    kind === "windbreak"
    ? kind
    : null;
}

type State =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "loaded"; data: NearbyContractorsData }
  | { phase: "failed" };

const advisorKindLabels: Record<Advisor["kind"], string> = {
  odr: "Doradztwo rolnicze",
  wody_polskie: "Wody Polskie",
  spolka_wodna: "Spółka wodna",
  gmina: "Urząd gminy",
};

function telHref(phone: string): string {
  return `tel:${phone.replace(/[^\d+]/g, "")}`;
}

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function distanceLabel(km: number): string {
  return `ok. ${Math.max(1, Math.round(km)).toLocaleString("pl-PL")} km`;
}

function Contact({
  phone,
  email,
  website,
  label,
}: {
  phone: string | null | undefined;
  email: string | null | undefined;
  website: string | null | undefined;
  label: string;
}) {
  const site = website ? safeHttpUrl(website) : null;
  if (!phone && !email && !site) return null;
  return (
    <p className="contractor-contact">
      {phone ? (
        <a href={telHref(phone)}>
          tel. {phone}
          <span className="visually-hidden"> – {label}</span>
        </a>
      ) : null}
      {email ? <a href={`mailto:${email}`}>{email}</a> : null}
      {site ? (
        <a href={site} target="_blank" rel="noopener noreferrer">
          {hostOf(site)}
          <span className="visually-hidden">
            {" "}
            – strona: {label} (otwiera się w nowej karcie)
          </span>
        </a>
      ) : null}
    </p>
  );
}

function AdvisorItem({ advisor }: { advisor: Advisor }) {
  const source = advisor.url ? safeHttpUrl(advisor.url) : null;
  return (
    <li className="contractor advisor">
      <p className="contractor-tag">{advisorKindLabels[advisor.kind]}</p>
      <p className="contractor-name">{advisor.name}</p>
      <p className="contractor-help">{advisor.helps_with}</p>
      {advisor.town || advisor.distance_km != null ? (
        <p className="contractor-where">
          {[
            advisor.town,
            advisor.distance_km != null
              ? distanceLabel(advisor.distance_km)
              : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}
      <Contact
        phone={advisor.phone}
        email={advisor.email}
        website={advisor.verified ? null : advisor.website}
        label={advisor.name}
      />
      {advisor.verified && advisor.quote ? (
        <SourceQuote
          text={advisor.quote}
          url={source}
          summary="Dane kontaktowe ze strony urzędu"
        />
      ) : source && advisor.verified ? (
        <p className="contractor-source">
          <a href={source} target="_blank" rel="noopener noreferrer">
            Źródło: {hostOf(source)}
          </a>
        </p>
      ) : null}
    </li>
  );
}

function FirmItem({ firm }: { firm: Firm }) {
  const where = [
    firm.town,
    firm.distance_km != null ? distanceLabel(firm.distance_km) : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <li className="contractor firm">
      <p className="contractor-name">{firm.name}</p>
      {where ? <p className="contractor-where">{where}</p> : null}
      {firm.services.length > 0 ? (
        <p className="contractor-services">{firm.services.join(", ")}</p>
      ) : null}
      <Contact
        phone={firm.phone}
        email={firm.email}
        website={firm.website}
        label={firm.name}
      />
      <SourceQuote
        text={firm.quote}
        url={firm.url}
        summary="Cytat ze strony firmy"
      />
    </li>
  );
}

function Body({ state, onRetry }: { state: State; onRetry: () => void }) {
  if (state.phase === "idle") return null;
  if (state.phase === "loading") {
    return (
      <div className="contractors-loading" aria-busy="true">
        <p role="status">Szukamy doradców i firm w okolicy…</p>
        <div className="local-skeleton no-print" aria-hidden="true">
          <span />
          <span />
        </div>
      </div>
    );
  }
  if (state.phase === "failed") {
    return (
      <div role="status">
        <p className="contractors-muted">
          Nie udało się teraz sprawdzić, kto pomoże w okolicy.
        </p>
        <button
          type="button"
          className="link-button no-print"
          onClick={onRetry}
        >
          Spróbuj ponownie
        </button>
      </div>
    );
  }
  const { data } = state;
  const showFirms = data.status !== "disabled";
  return (
    <>
      <p className="visually-hidden" role="status">
        {`Doradcy: ${data.advisors.length}. Firmy: ${data.firms.length}.`}
      </p>
      {data.advisors.length > 0 ? (
        <>
          <h4 className="contractors-heading">Bezpłatna pomoc</h4>
          <ul className="contractor-list" aria-label="Bezpłatni doradcy">
            {data.advisors.map((advisor) => (
              <AdvisorItem
                key={advisor.kind + advisor.name}
                advisor={advisor}
              />
            ))}
          </ul>
        </>
      ) : null}
      {showFirms ? (
        <>
          <h4 className="contractors-heading">Firmy w okolicy</h4>
          <p className="contractors-disclaimer">
            {data.disclaimer || DISCLAIMER}
          </p>
          {data.firms.length > 0 ? (
            <ul className="contractor-list" aria-label="Firmy w okolicy">
              {data.firms.map((firm) => (
                <FirmItem key={firm.website + firm.name} firm={firm} />
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
      {data.note ? <p className="contractors-muted">{data.note}</p> : null}
      {showFirms ? (
        <p className="contractors-muted">
          Szukano: {data.service}. Sprawdzono {formatTimestamp(data.checked_at)}
          .
        </p>
      ) : null}
    </>
  );
}

/**
 * "Kto to zrobi w okolicy" inside an expanded action card: free public advisors first, then
 * firms near the parcel. Nothing is requested until the farmer opens the block.
 */
export function NearbyContractors({ kind }: { kind: Action["kind"] }) {
  const env = useContext(ContractorsContext);
  const contractor = contractorKind(kind);
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<State>({ phase: "idle" });
  // Bumped on the first opening and on "Spróbuj ponownie"; 0 means nothing requested yet.
  const [request, setRequest] = useState(0);
  const bodyId = useId();
  const load = env?.load;
  const parcelId = env?.parcelId;

  useEffect(() => {
    if (request === 0 || !load || !parcelId || !contractor) return;
    const controller = new AbortController();
    let cancelled = false;
    const timer = window.setTimeout(
      () => controller.abort(),
      CONTRACTORS_TIMEOUT_MS,
    );
    setState({ phase: "loading" });
    load(parcelId, contractor, controller.signal)
      .then(
        (data) => {
          if (!cancelled) setState({ phase: "loaded", data });
        },
        () => {
          if (!cancelled) setState({ phase: "failed" });
        },
      )
      .finally(() => window.clearTimeout(timer));
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [request, load, parcelId, contractor]);

  if (!env || !contractor) return null;
  // No search key and no free fallback to show: the block disappears.
  if (
    state.phase === "loaded" &&
    state.data.status === "disabled" &&
    state.data.advisors.length === 0
  )
    return null;

  return (
    <section
      className="contractors"
      data-open={open}
      aria-label="Kto to zrobi w okolicy"
    >
      <button
        type="button"
        className="contractors-toggle"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => {
          setOpen(!open);
          if (!open && request === 0) setRequest(1);
        }}
      >
        <ChevronIcon className="chevron" size={14} />
        <span>Kto to zrobi w okolicy?</span>
      </button>
      <div id={bodyId} className="contractors-body" hidden={!open}>
        <Body state={state} onRetry={() => setRequest((n) => n + 1)} />
      </div>
    </section>
  );
}
