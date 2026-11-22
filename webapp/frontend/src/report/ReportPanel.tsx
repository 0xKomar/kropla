import { useEffect, useMemo, useRef, useState } from "react";
import type {
  Action,
  Crop,
  CropCode,
  Finding,
  ParcelReport,
  Partner,
  Risk,
} from "../api/types";
import { cropFallbackLabels, formatDate, formatHectares } from "../lib/format";
import {
  DropIcon,
  ExclamationIcon,
  InfoIcon,
  MapPinIcon,
  PersonIcon,
  PlusIcon,
  PrintIcon,
  CheckIcon,
  LeafIcon,
} from "../ui/icons";
import { Actions } from "./Actions";
import { Dashboard } from "./Dashboard";
import {
  type CallLinks,
  CallLinksContext,
  callLinksByAction,
  shownCall,
} from "./callLinks";
import {
  type EligibilityApi,
  EligibilityContext,
  type EligibilityEnv,
  reportFacts,
} from "./Eligibility";
import { FarmDecision } from "./FarmDecision";
import { Findings } from "./Findings";
import { FundingHint } from "./FundingHint";
import { fundingTotal } from "./FundingList";
import {
  actionableCallCount,
  hasLocalFundingSection,
  LocalFunding,
  localFundingOpensByDefault,
  type LocalFundingState,
  sortLocalCalls,
} from "./LocalFunding";
import { Partners } from "./Partners";
import { PrintCover } from "./PrintCover";
import { RegionalSwi } from "./RegionalSwi";
import { Risks } from "./Risks";
import { Section } from "./Section";
import { SourcesSection } from "./SourcesSection";
import { WaterSection } from "./WaterSection";

/** Scrolls a report element to the top of the panel, gently unless motion is reduced. */
function scrollToElement(target: Element | null | undefined) {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target?.scrollIntoView({
    behavior: reduce ? "auto" : "smooth",
    block: "start",
  });
}

export type SectionId =
  | "findings"
  | "actions"
  | "local"
  | "partners"
  | "risks"
  | "water"
  | "sources";

const defaultOpen: Record<SectionId, boolean> = {
  findings: false,
  actions: false,
  local: false,
  partners: false,
  risks: false,
  water: false,
  sources: false,
};

export interface ReportPanelProps {
  report: ParcelReport;
  crops: Crop[];
  visibleLayers: Record<string, boolean>;
  expandedActionId: string | null;
  /** Changes when a map pin asks the panel to scroll to its action. */
  scrollRequest: number;
  isDemo: boolean;
  /** "Nabory w twojej okolicy", loaded separately after the report; absent hides it. */
  localFunding?: LocalFundingState | null;
  /** "Czy się kwalifikuję?" checks; absent hides the buttons. */
  eligibility?: EligibilityApi | null;
  onExpandAction: (id: string | null) => void;
  onShowAction: (action: Action) => void;
  onShowFinding: (finding: Finding) => void;
  onShowPartner: (partner: Partner) => void;
  onToggleRisk: (risk: Risk, show: boolean) => void;
  onNewParcel: () => void;
  onChangeCrop?: (crop: CropCode) => void;
  /** Changes when the mobile tab bar asks to show a part of the report. */
  focusRequest?: { key: number; target: "top" | "measures" } | null;
}

export function ReportPanel({
  report,
  crops,
  visibleLayers,
  expandedActionId,
  scrollRequest,
  isDemo,
  localFunding,
  eligibility,
  onExpandAction,
  onShowAction,
  onShowFinding,
  onShowPartner,
  onToggleRisk,
  onNewParcel,
  onChangeCrop,
  focusRequest,
}: ReportPanelProps) {
  const [open, setOpen] = useState(defaultOpen);
  // The local calls arrive after the report: until the farmer toggles the section, it follows
  // what was found (collapsed when every call is already over).
  const [localToggled, setLocalToggled] = useState<{
    parcelId: string;
    open: boolean;
  } | null>(null);
  const localOpen =
    localToggled?.parcelId === report.parcel.id
      ? localToggled.open
      : localFunding
        ? localFundingOpensByDefault(localFunding)
        : defaultOpen.local;
  const localCount = localFunding ? actionableCallCount(localFunding) : 0;
  const rootRef = useRef<HTMLElement>(null);
  const toggle = (id: SectionId) => (value: boolean) =>
    setOpen((current) => ({ ...current, [id]: value }));

  useEffect(() => {
    if (!scrollRequest || !expandedActionId) return;
    setOpen((current) => ({ ...current, actions: true }));
    const frame = requestAnimationFrame(() => {
      const target = rootRef.current?.querySelector(
        `#action-${CSS.escape(expandedActionId)}`,
      );
      const reduce = window.matchMedia(
        "(prefers-reduced-motion: reduce)",
      ).matches;
      target?.scrollIntoView({
        behavior: reduce ? "auto" : "smooth",
        block: "nearest",
      });
      target?.querySelector<HTMLButtonElement>(".action-head")?.focus({
        preventScroll: true,
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [scrollRequest, expandedActionId]);

  useEffect(() => {
    if (!focusRequest) return;
    const frame = requestAnimationFrame(() => {
      const root = rootRef.current;
      if (!root) return;
      const target =
        focusRequest.target === "measures"
          ? (root.querySelector("#money-measures") ??
            root.querySelector("#actions"))
          : root;
      target?.scrollIntoView({ behavior: "auto", block: "start" });
    });
    return () => cancelAnimationFrame(frame);
  }, [focusRequest]);

  const showMeasures = () => {
    setOpen((current) => ({ ...current, actions: true }));
    requestAnimationFrame(() =>
      rootRef.current
        ?.querySelector("#money-measures")
        ?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  };

  const { parcel } = report;
  const memberIds = parcel.parcel_ids ?? [];
  const multiple = memberIds.length > 1;
  const district = [
    parcel.commune && `gm. ${parcel.commune}`,
    parcel.county && `pow. ${parcel.county}`,
  ]
    .filter(Boolean)
    .join(", ");
  const assessmentReason =
    report.water.assessment_unavailable_reason ??
    (report.water.status === "unavailable"
      ? multiple
        ? "Brakuje danych do oceny wody na wybranym obszarze."
        : "Brakuje danych do oceny wody na tej działce."
      : null);
  const cropLabel =
    crops.find((crop) => crop.code === report.crop)?.label ??
    cropFallbackLabels[report.crop];

  const title = multiple
    ? `Wspólny obszar · ${memberIds.length} ${memberIds.length <= 4 ? "działki" : "działek"}`
    : `Działka ${parcel.number}${parcel.precinct ? ` · ${parcel.precinct}` : ""}`;
  // Checks use the same Exa key as the local search: when that is off, so are the buttons.
  const [eligibilityOff, setEligibilityOff] = useState(false);
  const searchOff =
    localFunding?.phase === "loaded" && localFunding.data.status === "disabled";
  const eligibilityEnv = useMemo<EligibilityEnv | null>(
    () =>
      eligibility
        ? {
            api: eligibility,
            // A combined area has the id "combined"; its first parcel names the gmina.
            parcelId: report.parcel.parcel_ids?.[0] ?? report.parcel.id,
            analysisDate: report.analysis_date,
            facts: reportFacts(report, cropLabel),
            disabled: eligibilityOff || searchOff,
            onDisabled: () => setEligibilityOff(true),
          }
        : null,
    [eligibility, report, cropLabel, eligibilityOff, searchOff],
  );

  /** Runs after React has shown a section that was just opened. */
  const afterRender = (run: (root: HTMLElement) => void) =>
    requestAnimationFrame(() => {
      if (rootRef.current) run(rootRef.current);
    });

  const openSection = (id: SectionId) => {
    if (id === "local")
      setLocalToggled({ parcelId: report.parcel.id, open: true });
    else toggle(id)(true);
  };

  const goToSection = (id: SectionId) => {
    openSection(id);
    afterRender((root) => {
      const section = root.querySelector(`#${id}`);
      scrollToElement(section);
      section
        ?.querySelector<HTMLButtonElement>(".section-button")
        ?.focus({ preventScroll: true });
    });
  };

  /** From a local call: open the matching action and show it on the map. */
  const goToAction = (action: Action) => {
    openSection("actions");
    onExpandAction(action.id);
    onShowAction(action);
    afterRender((root) => {
      const card = root.querySelector(`#action-${CSS.escape(action.id)}`);
      scrollToElement(card);
      card
        ?.querySelector<HTMLButtonElement>(".action-head")
        ?.focus({ preventScroll: true });
    });
  };

  const loadedCalls =
    localFunding?.phase === "loaded" && localFunding.data.status === "ok"
      ? localFunding.data.items
      : null;
  const callLinks = useMemo<CallLinks | null>(
    () =>
      loadedCalls
        ? {
            byAction: callLinksByAction(
              sortLocalCalls(loadedCalls),
              report.actions,
              report.analysis_date,
            ),
            onGoToCall: (domId: string) => {
              setLocalToggled({ parcelId: report.parcel.id, open: true });
              requestAnimationFrame(() => {
                const card = rootRef.current?.querySelector<HTMLElement>(
                  `#${CSS.escape(domId)}`,
                );
                scrollToElement(card);
                card?.focus({ preventScroll: true });
              });
            },
          }
        : null,
    [loadedCalls, report.actions, report.analysis_date, report.parcel.id],
  );
  const callStatuses = (loadedCalls ?? []).map(
    (call) => shownCall(call).status,
  );
  const openCalls = callStatuses.filter((status) => status === "open").length;
  const upcomingCalls = callStatuses.filter(
    (status) => status === "upcoming",
  ).length;
  const showActions = !assessmentReason && report.actions.length > 0;

  return (
    <EligibilityContext.Provider value={eligibilityEnv}>
      <CallLinksContext.Provider value={callLinks}>
        <article
          className="report"
          ref={rootRef}
          aria-labelledby="report-title"
        >
          <header className="report-header">
            <p className="eyebrow">
              Raport wodny
              {isDemo ? " · dane przykładowe" : ""}
            </p>
            <h2 id="report-title" className="report-title">
              {title}
            </h2>
            <p className="report-meta">
              {district ? `${district} · ` : ""}
              {formatHectares(parcel.area_ha)}
            </p>
            <p className="report-meta">
              {cropLabel} · stan na {formatDate(report.analysis_date)}
            </p>
            <p className={multiple ? "report-meta" : "report-id print-only"}>
              {multiple
                ? `Działki: ${memberIds.join(", ")}`
                : `Identyfikator działki: ${parcel.id}`}
            </p>
            <div className="report-actions no-print">
              <button
                type="button"
                className="button button-secondary"
                onClick={async () => {
                  const url = rootRef.current
                    ?.querySelector(".print-map image")
                    ?.getAttribute("href");
                  if (url) {
                    const image = new Image();
                    image.src = url;
                    try {
                      await image.decode();
                    } catch {
                      /* The vector map still prints. */
                    }
                  }
                  window.print();
                }}
              >
                <PrintIcon size={16} />
                Drukuj / zapisz PDF
              </button>
              <button
                type="button"
                className="button button-secondary"
                onClick={onNewParcel}
              >
                <PlusIcon size={16} />
                Nowa działka
              </button>
            </div>
          </header>

          <p className="headline">{report.headline}</p>
          {report.terrain_mode === "overview" ? (
            <p className="assessment-notice">
              Podgląd terenu 5 m. Raport pomija lokalizacje zbiorników, zastawek
              i pasów drzew.
            </p>
          ) : null}
          {assessmentReason ? (
            <p className="assessment-notice">{assessmentReason}</p>
          ) : null}

          <FarmDecision
            report={report}
            reason={assessmentReason}
            onAction={(action) => {
              toggle("actions")(true);
              onExpandAction(action.id);
              requestAnimationFrame(() =>
                rootRef.current
                  ?.querySelector<HTMLButtonElement>(
                    `#action-${CSS.escape(action.id)} .action-head`,
                  )
                  ?.focus(),
              );
            }}
            onRisk={(risk) => onToggleRisk(risk, true)}
          />

          <FundingHint
            total={showActions ? fundingTotal(report.actions) : 0}
            openCalls={openCalls}
            upcomingCalls={upcomingCalls}
            onTotal={() => goToSection("actions")}
            onCalls={() => goToSection("local")}
          />

          <PrintCover
            report={report}
            visibleLayers={visibleLayers}
            title={title}
            district={district}
            crop={cropLabel}
            isDemo={isDemo}
            reason={assessmentReason}
          />
          {!assessmentReason && (
            <Dashboard
              report={report}
              onChangeCrop={(code) => onChangeCrop?.(code)}
              onOpenMeasures={showMeasures}
            />
          )}

          {showActions ? (
            <Section
              id="actions"
              title="Co warto zrobić"
              icon={<CheckIcon size={16} />}
              count={report.actions.length}
              open={open.actions}
              onToggle={toggle("actions")}
            >
              <Actions
                key={
                  report.generated_at +
                  parcel.id +
                  report.analysis_date +
                  report.crop
                }
                actions={report.actions}
                partners={report.partners}
                sources={report.sources}
                expandedId={expandedActionId}
                onExpand={onExpandAction}
                onShow={onShowAction}
              />
            </Section>
          ) : null}

          {hasLocalFundingSection(localFunding) ? (
            <Section
              id="local"
              title="Nabory w twojej okolicy"
              icon={<MapPinIcon size={16} />}
              {...(localCount > 0 ? { count: localCount } : {})}
              open={localOpen}
              onToggle={(value: boolean) =>
                setLocalToggled({ parcelId: report.parcel.id, open: value })
              }
            >
              <LocalFunding
                state={localFunding}
                commune={parcel.commune}
                analysisDate={report.analysis_date}
                {...(showActions
                  ? { actions: report.actions, onGoToAction: goToAction }
                  : {})}
              />
            </Section>
          ) : null}

          <Section
            id="findings"
            title={
              assessmentReason
                ? "Obserwacje do sprawdzenia w terenie"
                : "Obserwacje z modelu"
            }
            icon={<InfoIcon size={16} />}
            open={open.findings}
            onToggle={toggle("findings")}
          >
            <Findings
              findings={report.findings}
              sources={report.sources}
              onShow={onShowFinding}
            />
          </Section>

          {!assessmentReason && report.partners.length > 0 ? (
            <Section
              id="partners"
              title="Z kim się dogadać"
              icon={<PersonIcon size={16} />}
              count={report.partners.length}
              open={open.partners}
              onToggle={toggle("partners")}
            >
              <Partners
                partners={report.partners}
                actions={report.actions}
                onShow={onShowPartner}
              />
            </Section>
          ) : null}

          {report.risks.length > 0 ? (
            <Section
              id="risks"
              title={
                assessmentReason
                  ? "Warstwy i obserwacje terenu"
                  : "Miejsca narażone"
              }
              icon={<ExclamationIcon size={16} />}
              count={report.risks.length}
              open={open.risks}
              onToggle={toggle("risks")}
            >
              <Risks
                risks={report.risks}
                sources={report.sources}
                visibleLayers={visibleLayers}
                onToggle={onToggleRisk}
              />
            </Section>
          ) : null}

          <Section
            id="water"
            title="Historia wody na działce"
            icon={<DropIcon size={16} />}
            open={open.water}
            onToggle={toggle("water")}
          >
            <WaterSection water={report.water} sources={report.sources} />
            {!isDemo && report.regional_swi ? (
              <RegionalSwi report={report} />
            ) : null}
          </Section>

          <Section
            id="sources"
            title="Skąd są dane"
            icon={<LeafIcon size={16} />}
            open={open.sources}
            onToggle={toggle("sources")}
          >
            <SourcesSection report={report} />
          </Section>
        </article>
      </CallLinksContext.Provider>
    </EligibilityContext.Provider>
  );
}
