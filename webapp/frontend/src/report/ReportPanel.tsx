import { useEffect, useRef, useState } from "react";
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
import { FarmDecision } from "./FarmDecision";
import { Findings } from "./Findings";
import {
  actionableCallCount,
  hasLocalFundingSection,
  LocalFunding,
  localFundingOpensByDefault,
  type LocalFundingState,
} from "./LocalFunding";
import { Partners } from "./Partners";
import { PrintMap } from "./PrintMap";
import { RegionalSwi } from "./RegionalSwi";
import { Risks } from "./Risks";
import { Section } from "./Section";
import { SourcesSection } from "./SourcesSection";
import { WaterSection } from "./WaterSection";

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

  return (
    <article className="report" ref={rootRef} aria-labelledby="report-title">
      <header className="report-header">
        <p className="eyebrow">
          Raport wodny
          {isDemo ? " · dane przykładowe" : ""}
        </p>
        <h2 id="report-title" className="report-title">
          {multiple
            ? `Wspólny obszar · ${memberIds.length} ${memberIds.length <= 4 ? "działki" : "działek"}`
            : `Działka ${parcel.number}${parcel.precinct ? ` · ${parcel.precinct}` : ""}`}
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
            onClick={() => window.print()}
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
          Podgląd terenu 5 m. Raport pomija lokalizacje zbiorników, zastawek i
          pasów drzew.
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
      {!assessmentReason ? (
        <Dashboard
          report={report}
          onChangeCrop={(code) => onChangeCrop?.(code)}
          onOpenMeasures={showMeasures}
        />
      ) : null}

      <PrintMap report={report} visibleLayers={visibleLayers} />

      {!assessmentReason && report.actions.length > 0 ? (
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
          <LocalFunding state={localFunding} commune={parcel.commune} />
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
          <RegionalSwi swi={report.regional_swi} />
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
  );
}
