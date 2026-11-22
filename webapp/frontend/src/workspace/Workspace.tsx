import { type ReactNode, useEffect, useRef } from "react";
import type {
  Action,
  Crop,
  CropCode,
  ParcelReport,
  Finding,
  Risk,
} from "../api/types";
import polaAvatar from "../assets/pola.png";
import {
  actionKindLabels,
  cropFallbackLabels,
  formatHectares,
  formatPln,
  isoDay,
  minAnalysisDay,
  formatDate,
} from "../lib/format";
import {
  downloadText,
  neighbourConsent,
  weirNotification,
} from "../lib/notices";
import {
  type ParcelPlan,
  planProgress,
  stageLabels,
  stageOrder,
  stepsFor,
  toggleStep,
  togglePlanned,
} from "../lib/plan";
import { fundingTotal } from "../report/FundingList";
import {
  LocalFunding,
  hasLocalFundingSection,
  actionableCallCount,
  type LocalFundingState,
} from "../report/LocalFunding";
import { Why } from "../report/Why";
import { fieldDecision } from "../report/fieldDecision";
import { RegionalSwi } from "../report/RegionalSwi";
import { WaterSection } from "../report/WaterSection";
import { Findings } from "../report/Findings";
import { Risks } from "../report/Risks";
import { SourcesSection } from "../report/SourcesSection";
import {
  CausesCard,
  CropsCard,
  IncomeCard,
  MeasuresCard,
  StatTiles,
  TopPick,
  WaterGauge,
} from "../report/Dashboard";
import {
  CheckIcon,
  DropIcon,
  MapPinIcon,
  PlusIcon,
  PrintIcon,
  SearchIcon,
} from "../ui/icons";

export type Page = "pulpit" | "dzialania" | "mapa";

export const pageLabels: Record<Page, string> = {
  pulpit: "Pulpit",
  dzialania: "Działania i wnioski",
  mapa: "Mapa",
};

export interface WorkspaceProps {
  report: ParcelReport;
  crops: Crop[];
  page: Exclude<Page, "mapa">;
  isMobile: boolean;
  polaOpen: boolean;
  polaAnswer: string | null;
  plan: ParcelPlan;
  actionResources?: ReactNode;
  localFunding?: LocalFundingState | null;
  onOpenFundingAction: (action: Action) => void;
  onShowFinding: (finding: Finding) => void;
  onToggleRisk: (risk: Risk, show: boolean) => void;
  visibleLayers: Record<string, boolean>;
  onPage: (page: Page) => void;
  onCropChange: (crop: CropCode) => void;
  onDateChange: (day: string) => void;
  onPlanChange: (plan: ParcelPlan) => void;
  onTogglePola: () => void;
  onNewParcel: () => void;
  /** Back to the map to add another parcel to this analysis (one area, up to 10). */
  onAddParcel: () => void;
  onPrint: () => void;
  onShowAction: (action: Action) => void;
  onLayerToggle: (id: string, visible: boolean) => void;
  /** Where the embedded map must sit (desktop Pulpit), in viewport pixels. */
  onMapSlot: (rect: DOMRect | null) => void;
}

/** The farmer's workspace once a report is ready: Pulpit and Działania i wnioski. */
export function Workspace(props: WorkspaceProps) {
  const { report, page, isMobile } = props;
  return (
    <div
      className="ws"
      data-page={page}
      data-mobile={isMobile || undefined}
      data-pola={props.polaOpen && !isMobile ? "open" : undefined}
    >
      <WorkspaceHeader {...props} />
      <main className="ws-main" aria-label={pageLabels[page]}>
        {page === "pulpit" ? (
          <PulpitPage {...props} />
        ) : (
          <DzialaniaPage {...props} />
        )}
      </main>
      <p className="visually-hidden" aria-live="polite">
        {`${pageLabels[page]} · działka ${report.parcel.number}`}
      </p>
    </div>
  );
}

function cropLabel(crops: Crop[], code: CropCode): string {
  return crops.find((c) => c.code === code)?.label ?? cropFallbackLabels[code];
}

function WorkspaceHeader({
  report,
  crops,
  page,
  isMobile,
  polaOpen,
  onPage,
  onCropChange,
  onDateChange,
  onTogglePola,
  onNewParcel,
  onAddParcel,
  onPrint,
}: WorkspaceProps) {
  const { parcel } = report;
  const multiple = (parcel.parcel_ids ?? []).length > 1;
  const today = new Date();
  return (
    <header className="ws-header">
      <div className="ws-brand">
        <span className="ws-logo" aria-hidden="true">
          <DropIcon size={18} />
        </span>
        <span className="ws-brand-name">Kropla</span>
      </div>
      <div className="ws-parcel">
        <h1 className="ws-parcel-title">
          {multiple
            ? `Wspólny obszar · ${parcel.parcel_ids?.length} ${(parcel.parcel_ids?.length ?? 0) < 5 ? "działki" : "działek"}`
            : `Działka ${parcel.number}`}
        </h1>
        <span className="ws-parcel-meta">
          {(multiple
            ? [
                (parcel.parcel_ids ?? [])
                  .map((id) => id.split(".").pop())
                  .join(", "),
                formatHectares(parcel.area_ha),
              ]
            : [parcel.precinct, formatHectares(parcel.area_ha)]
          )
            .filter(Boolean)
            .join(" · ")}
        </span>
      </div>
      <div className="ws-controls">
        <label className="ws-field">
          <span className="visually-hidden">Uprawa</span>
          <select
            className="ws-select"
            value={report.crop}
            onChange={(event) => onCropChange(event.target.value as CropCode)}
          >
            {crops.map((c) => (
              <option key={c.code} value={c.code}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        {!isMobile ? (
          <label className="ws-field">
            <span className="visually-hidden">Data analizy</span>
            <input
              className="ws-select ws-date"
              type="date"
              min={minAnalysisDay(today)}
              max={isoDay(today)}
              value={report.analysis_date}
              onChange={(event) => {
                if (event.target.value) onDateChange(event.target.value);
              }}
            />
          </label>
        ) : null}
      </div>
      {!isMobile ? (
        <nav className="ws-nav" aria-label="Widoki">
          {(["pulpit", "dzialania", "mapa"] as const).map((p) => (
            <button
              key={p}
              type="button"
              className="ws-nav-item"
              aria-current={p === page ? "page" : undefined}
              onClick={() => onPage(p)}
            >
              {pageLabels[p]}
            </button>
          ))}
        </nav>
      ) : null}
      <div className="ws-actions">
        <button
          type="button"
          className="ws-add-parcel"
          onClick={onAddParcel}
          disabled={(parcel.parcel_ids ?? []).length >= 10}
        >
          <PlusIcon size={16} />
          <span>Dodaj działkę</span>
        </button>
        <button
          type="button"
          className="ws-icon-button"
          aria-label="Drukuj raport"
          title="Drukuj raport"
          onClick={onPrint}
        >
          <PrintIcon size={18} />
        </button>
        {!isMobile ? (
          <>
            <button
              type="button"
              className="ws-icon-button"
              aria-label="Nowa analiza"
              title="Nowa analiza"
              onClick={onNewParcel}
            >
              <SearchIcon size={18} />
            </button>
            <button
              type="button"
              className="ws-pola-button"
              aria-pressed={polaOpen}
              aria-label="Pola"
              title="Pola – asystentka"
              onClick={onTogglePola}
            >
              <img src={polaAvatar} alt="" />
              Pola
            </button>
          </>
        ) : null}
      </div>
    </header>
  );
}

/* ------------------------------------------------------------------ Pulpit */

function DashboardFunding({
  report,
  localFunding,
  onPage,
  onOpenFundingAction,
}: WorkspaceProps) {
  const total = fundingTotal(report.actions);
  const showCalls = hasLocalFundingSection(localFunding);
  const hasPrograms = report.actions.some((action) => action.funding?.length);
  if (!showCalls && !hasPrograms) return null;
  return (
    <section className="k-card" aria-label="Dofinansowania">
      <h2 className="k-card-title">Dofinansowania</h2>
      {total > 0 && (
        <p>
          Szacowane wsparcie dla działań na tej działce:{" "}
          <strong>ok. {formatPln(total)}</strong>.
        </p>
      )}
      {showCalls && (
        <details key={report.parcel.id}>
          <summary>
            Nabory w twojej okolicy
            {localFunding.phase === "loaded" &&
            localFunding.data.status === "ok"
              ? ` · otwarte i zapowiedziane: ${actionableCallCount(localFunding)}`
              : ""}
          </summary>
          <LocalFunding
            state={localFunding}
            commune={report.parcel.commune}
            analysisDate={report.analysis_date}
            actions={report.actions}
            onGoToAction={onOpenFundingAction}
          />
        </details>
      )}
      {hasPrograms && (
        <button
          type="button"
          className="k-btn k-btn-ghost"
          onClick={() => onPage("dzialania")}
        >
          Sprawdź dopłaty do działań
        </button>
      )}
    </section>
  );
}

function PulpitPage(props: WorkspaceProps) {
  const { report, isMobile, onMapSlot } = props;
  const money =
    report.economics?.status === "available" ? report.economics : null;
  const now = report.water.current ?? null;
  const seasons =
    report.water.status === "available"
      ? [...report.water.seasons].sort((a, b) => a.year - b.year)
      : [];
  const complete = seasons.filter((s) => !s.partial);
  const dry = complete.filter(
    (s) => s.rating === "dry" || s.rating === "very_dry",
  );
  const allowRecommendation =
    report.water.status === "available" &&
    !report.water.assessment_unavailable_reason;
  const slot = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isMobile) {
      onMapSlot(null);
      return;
    }
    const el = slot.current;
    if (!el) return;
    const update = () => onMapSlot(el.getBoundingClientRect());
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    window.addEventListener("resize", update);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", update);
      onMapSlot(null);
    };
  }, [isMobile, onMapSlot]);

  return (
    <div className="ws-pulpit">
      {!isMobile ? (
        <section className="ws-map-card" aria-label="Mapa działki">
          <div className="ws-map-slot" ref={slot} />
          <LayerChips {...props} />
        </section>
      ) : null}
      <div className="ws-side">
        {report.terrain_mode === "overview" && (
          <p className="k-card">
            Podgląd terenu 5 m. Lokalizacje inwestycji wymagają pełnej analizy.
          </p>
        )}
        {(report.parcel.parcel_ids?.length ?? 0) > 1 && (
          <p>Działki: {report.parcel.parcel_ids?.join(", ")}</p>
        )}
        <AgentCard {...props} />
        <DashboardFunding {...props} />
        {now && now.date === report.analysis_date ? (
          <WaterGauge now={now} />
        ) : (
          <section className="k-card ws-quiet">
            <div className="k-card-head">
              <h2 className="k-card-title">Woda w glebie</h2>
              <span className="k-unit">{formatDate(report.analysis_date)}</span>
            </div>
            <p className="ws-summary-detail">
              {report.water.assessment_unavailable_reason ||
                "Model nie wyliczył wilgotności gleby na ten dzień."}
            </p>
            {now && now.date < report.analysis_date && (
              <p className="ws-summary-detail">
                Ostatni bilans: {formatDate(now.date)} · {now.soil_water_pct}%
                pojemności strefy korzeni.
              </p>
            )}
          </section>
        )}
        <section className="k-card">
          <h2 className="k-card-title">Historia niedoborów wody</h2>
          <p>
            {complete.length
              ? `Sezony suche lub bardzo suche: ${dry.length} z ${complete.length} zakończonych sezonów.`
              : "Brak pełnych sezonów do porównania."}
          </p>
          {(seasons.length > 0 ||
            report.water.soil ||
            report.water.stations.length > 0) && (
            <details>
              <summary>
                {seasons.length
                  ? "Wyniki rok po roku"
                  : "Gleba i dane pogodowe"}
              </summary>
              <WaterSection water={report.water} sources={report.sources} />
            </details>
          )}
          {!!report.water.omitted_season_years?.length && (
            <p className="ws-summary-detail">
              Pominięte sezony: {report.water.omitted_season_years.join(", ")}.
            </p>
          )}
        </section>
        {report.regional_swi && (
          <details className="k-card">
            <summary>Dane satelitarne dla uprawy</summary>
            <RegionalSwi report={report} />
          </details>
        )}
        {money ? (
          <>
            {allowRecommendation && (
              <TopPick money={money} onOpen={() => props.onPage("dzialania")} />
            )}
            <CausesCard money={money} />
            <StatTiles money={money} />
            <IncomeCard money={money} />
            {money.why && (
              <details className="k-card">
                <summary>Założenia ekonomiczne</summary>
                <Why why={money.why} sources={report.sources} />
              </details>
            )}
          </>
        ) : null}
        <ActionsSummary {...props} />
        {report.findings.length > 0 && (
          <details className="k-card">
            <summary>Obserwacje z modelu</summary>
            <Findings
              findings={report.findings}
              sources={report.sources}
              onShow={props.onShowFinding}
            />
          </details>
        )}
        {report.risks.length > 0 && (
          <details className="k-card">
            <summary>Miejsca narażone</summary>
            <Risks
              risks={report.risks}
              sources={report.sources}
              visibleLayers={props.visibleLayers}
              onToggle={props.onToggleRisk}
            />
          </details>
        )}
        <details className="k-card">
          <summary>Źródła i ograniczenia</summary>
          <SourcesSection report={report} />
        </details>
        {isMobile ? (
          <button
            type="button"
            className="k-btn ws-wide-button"
            onClick={() => props.onPage("mapa")}
          >
            <MapPinIcon size={18} />
            Otwórz mapę
          </button>
        ) : null}
      </div>
    </div>
  );
}

function LayerChips({ report, visibleLayers, onLayerToggle }: WorkspaceProps) {
  const layers = report.layers.filter(
    (l) => l.group !== "context" && l.data.features.length > 0,
  );
  if (!layers.length) return null;
  return (
    <fieldset className="ws-chips">
      <legend className="visually-hidden">Warstwy na mapie</legend>
      {layers.slice(0, 8).map((layer) => {
        const on = visibleLayers[layer.id] ?? layer.visible;
        return (
          <button
            key={layer.id}
            type="button"
            className="ws-chip"
            aria-pressed={on}
            onClick={() => onLayerToggle(layer.id, !on)}
          >
            <i
              aria-hidden="true"
              style={{ background: layer.style.color }}
              data-kind={layer.style.kind}
            />
            {layer.title}
          </button>
        );
      })}
    </fieldset>
  );
}

function AgentCard({
  report,
  plan,
  polaAnswer,
  isMobile,
  onTogglePola,
  onPage,
}: WorkspaceProps) {
  const progress = planProgress(plan, report.actions);
  const current = progress.stage;
  const reached = (stage: (typeof stageOrder)[number]) =>
    stageOrder.indexOf(stage) < stageOrder.indexOf(current) ||
    (stage === "done" && current === "done");
  const status = progress.next
    ? `${progress.next.step.label} (${progress.next.action.title.toLowerCase()})`
    : current === "done"
      ? "Plan wykonany."
      : report.headline;
  const decision = fieldDecision(
    report,
    report.water.assessment_unavailable_reason ??
      (report.water.status === "unavailable" ? "unavailable" : null),
  );
  const showDecision = !progress.next && current !== "done" && decision;
  return (
    <section className="k-agent ws-agent" aria-label="Pola – asystentka">
      <div className="k-agent-row">
        <img className="ws-agent-avatar" src={polaAvatar} alt="" />
        <div className="ws-agent-copy">
          <span className="ws-agent-name">Pola</span>
          <p className="k-agent-text">{status}</p>
          {showDecision && (
            <div className="ws-summary-detail">
              {decision.action && (
                <p>
                  <strong>{decision.action.title}</strong>
                  {decision.benefit && <> · {decision.benefit}</>}
                </p>
              )}
              <p>
                <strong>Pierwszy krok.</strong> {decision.step}
              </p>
            </div>
          )}
        </div>
      </div>
      <ol className="ws-stages" aria-label="Etap">
        {stageOrder.slice(0, 4).map((stage) => (
          <li
            key={stage}
            data-state={
              stage === current ? "current" : reached(stage) ? "done" : "todo"
            }
          >
            {reached(stage) ? <CheckIcon size={12} /> : null}
            {stageLabels[stage]}
          </li>
        ))}
      </ol>
      {polaAnswer ? <p className="ws-agent-answer">{polaAnswer}</p> : null}
      <div className="ws-agent-buttons">
        <button
          type="button"
          className="k-btn k-btn-primary"
          onClick={() => onPage("dzialania")}
        >
          {progress.total
            ? `Mój plan · ${progress.done}/${progress.total}`
            : report.actions.length
              ? `Wybierz działania (${report.actions.length})`
              : "Działania i wnioski"}
        </button>
        {!isMobile ? (
          <button
            type="button"
            className="k-btn k-btn-ghost"
            onClick={onTogglePola}
          >
            Zapytaj Polę
          </button>
        ) : null}
      </div>
    </section>
  );
}

function ActionsSummary({ report, plan, onPage }: WorkspaceProps) {
  const top = [...report.actions]
    .sort((a, b) => a.priority - b.priority)
    .slice(0, 3);
  if (!top.length) return null;
  return (
    <section className="k-card" aria-labelledby="ws-actions-title">
      <div className="k-card-head">
        <h2 className="k-card-title" id="ws-actions-title">
          Co zrobić
        </h2>
        <span className="k-unit">{report.actions.length}</span>
      </div>
      <ul className="ws-mini-actions">
        {top.map((a) => (
          <li key={a.id}>
            <span className="ws-mini-id">{a.id}</span>
            <span className="ws-mini-title">{a.title}</span>
            {plan[a.id] ? (
              <span className="k-badge k-badge-good">W planie</span>
            ) : (
              <span className="k-badge k-badge-muted">
                {actionKindLabels[a.kind]}
              </span>
            )}
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="k-btn k-btn-ghost ws-wide-button"
        onClick={() => onPage("dzialania")}
      >
        Wszystkie działania i wnioski
      </button>
    </section>
  );
}

/* ------------------------------------------------------- Działania i wnioski */

function DzialaniaPage(props: WorkspaceProps) {
  const { report, onCropChange } = props;
  const money =
    report.economics?.status === "available" ? report.economics : null;
  const weirs = report.actions.filter((a) => a.kind === "weir" && a.backwater);

  return (
    <div className="ws-page">
      <h2 className="ws-page-title">Działania i wnioski</h2>
      <PlanTracker {...props} />
      {money ? (
        <div className="ws-grid-2">
          <MeasuresCard money={money} />
          <CropsCard money={money} onChangeCrop={onCropChange} />
        </div>
      ) : null}
      {weirs.length ? (
        <section aria-labelledby="ws-weirs-title" className="ws-block">
          <h3 className="ws-block-title" id="ws-weirs-title">
            Zastawki na rowach
          </h3>
          <div className="ws-grid-2">
            {weirs.map((a) => (
              <WeirCard key={a.id} action={a} {...props} />
            ))}
          </div>
        </section>
      ) : null}
      {props.actionResources}
    </div>
  );
}

function PlanTracker({ report, plan, onPlanChange }: WorkspaceProps) {
  const planned = report.actions.filter((a) => plan[a.id]);
  const progress = planProgress(plan, report.actions);
  return (
    <section className="k-card ws-plan" aria-labelledby="ws-plan-title">
      <div className="k-card-head">
        <h3 className="k-card-title" id="ws-plan-title">
          Mój plan
        </h3>
        {progress.total ? (
          <span className="k-badge k-badge-good">
            {progress.done} z {progress.total}
          </span>
        ) : null}
      </div>
      <ol className="ws-stages ws-stages-wide" aria-label="Etap">
        {stageOrder.slice(0, 4).map((stage) => {
          const i = stageOrder.indexOf(stage);
          const c = stageOrder.indexOf(progress.stage);
          return (
            <li
              key={stage}
              data-state={i === c ? "current" : i < c ? "done" : "todo"}
            >
              {i < c ? <CheckIcon size={12} /> : null}
              {stageLabels[stage]}
            </li>
          );
        })}
      </ol>
      {planned.length ? (
        <ul className="ws-plan-list">
          {planned.map((a) => (
            <li key={a.id}>
              <span className="ws-plan-name">
                <span className="ws-mini-id">{a.id}</span>
                {a.title}
              </span>
              <ul className="ws-steps">
                {stepsFor(a).map((step) => {
                  const done = plan[a.id]?.done.includes(step.id) ?? false;
                  return (
                    <li key={step.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={done}
                          onChange={() =>
                            onPlanChange(toggleStep(plan, a.id, step.id))
                          }
                        />
                        <span>{step.label}</span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">Dodaj działania do planu z listy poniżej.</p>
      )}
    </section>
  );
}

const procedureBadge = {
  none: { label: "Bez pozwolenia", tone: "good" },
  consent: { label: "Zgoda sąsiada", tone: "warn" },
  permit: { label: "Pozwolenie", tone: "warn" },
} as const;

function WeirCard({
  action,
  report,
  plan,
  onPlanChange,
  onShowAction,
}: WorkspaceProps & { action: Action }) {
  const b = action.backwater;
  if (!b) return null;
  const badge = procedureBadge[b.procedure];
  const parcel = report.parcel;
  return (
    <section className="k-card ws-weir" aria-labelledby={`weir-${action.id}`}>
      <div className="k-card-head">
        <h4 className="k-card-title" id={`weir-${action.id}`}>
          Zastawka {action.id}
        </h4>
        <span className={`k-badge k-badge-${badge.tone}`}>{badge.label}</span>
      </div>
      <ul className="ws-backwater">
        <li>
          <span>Twoja działka</span>
          <b>{Math.round(b.own_m)} m</b>
        </li>
        {(b.neighbours ?? []).map((n) => (
          <li
            key={n.parcel_id}
            data-consent={b.procedure === "consent" || undefined}
            data-neighbour={b.procedure !== "consent" || undefined}
          >
            <span>Dz. {n.number}</span>
            <b>{Math.round(n.length_m)} m</b>
          </li>
        ))}
        {b.unattributed_m >= 5 ? (
          <li data-consent={b.procedure === "consent" || undefined}>
            <span>Nieustalone działki</span>
            <b>{Math.round(b.unattributed_m)} m</b>
          </li>
        ) : null}
      </ul>
      <div className="ws-weir-buttons">
        {b.procedure !== "permit" ? (
          <button
            type="button"
            className="k-btn k-btn-primary"
            onClick={() =>
              downloadText(
                `powiadomienie-wody-polskie-${action.id}.txt`,
                weirNotification(action, parcel),
              )
            }
          >
            Powiadomienie do Wód Polskich
          </button>
        ) : null}
        {(b.procedure === "consent" ? (b.neighbours ?? []) : []).map((n) => (
          <button
            key={n.parcel_id}
            type="button"
            className="k-btn k-btn-ghost"
            onClick={() =>
              downloadText(
                `zgoda-dzialka-${n.number.replace("/", "-")}.txt`,
                neighbourConsent(action, parcel, n),
              )
            }
          >
            Zgoda: dz. {n.number}
          </button>
        ))}
        <button
          type="button"
          className="k-btn k-btn-ghost"
          onClick={() => onShowAction(action)}
        >
          <MapPinIcon size={16} />
          Na mapie
        </button>
        <button
          type="button"
          className="k-btn k-btn-ghost"
          aria-pressed={Boolean(plan[action.id])}
          onClick={() => onPlanChange(togglePlanned(plan, action.id))}
        >
          {plan[action.id] ? "W planie" : "Dodaj do planu"}
        </button>
      </div>
    </section>
  );
}

export { cropLabel };
