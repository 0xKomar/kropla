import { useEffect, useRef, useState } from "react";
import type {
  Action,
  Crop,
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
  PersonIcon,
  PlusIcon,
  PrintIcon,
  CheckIcon,
  LeafIcon,
} from "../ui/icons";
import { Actions } from "./Actions";
import { Findings } from "./Findings";
import { Partners } from "./Partners";
import { PrintMap } from "./PrintMap";
import { Risks } from "./Risks";
import { Section } from "./Section";
import { SourcesSection } from "./SourcesSection";
import { WaterSection } from "./WaterSection";

export type SectionId =
  | "findings"
  | "actions"
  | "partners"
  | "risks"
  | "water"
  | "sources";

const defaultOpen: Record<SectionId, boolean> = {
  findings: true,
  actions: true,
  partners: false,
  risks: true,
  water: true,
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
  onExpandAction: (id: string | null) => void;
  onShowAction: (action: Action) => void;
  onShowFinding: (finding: Finding) => void;
  onShowPartner: (partner: Partner) => void;
  onToggleRisk: (risk: Risk, show: boolean) => void;
  onNewParcel: () => void;
}

export function ReportPanel({
  report,
  crops,
  visibleLayers,
  expandedActionId,
  scrollRequest,
  isDemo,
  onExpandAction,
  onShowAction,
  onShowFinding,
  onShowPartner,
  onToggleRisk,
  onNewParcel,
}: ReportPanelProps) {
  const [open, setOpen] = useState(defaultOpen);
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

  const { parcel } = report;
  const cropLabel =
    crops.find((crop) => crop.code === report.crop)?.label ??
    cropFallbackLabels[report.crop];

  return (
    <article className="report" ref={rootRef} aria-labelledby="report-title">
      <header className="report-header">
        <p className="eyebrow">
          Raport wodny{isDemo ? " · dane przykładowe" : ""}
        </p>
        <h1 id="report-title" className="report-title">
          Działka {parcel.number} · {parcel.precinct}
        </h1>
        <p className="report-meta">
          gm. {parcel.commune}, pow. {parcel.county} ·{" "}
          {formatHectares(parcel.area_ha)}
        </p>
        <p className="report-meta">
          {cropLabel} · stan na {formatDate(report.analysis_date)}
        </p>
        <p className="report-id print-only">
          Identyfikator działki: {parcel.id}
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

      <PrintMap report={report} visibleLayers={visibleLayers} />

      <Section
        id="findings"
        title="Najważniejsze"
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

      {report.actions.length > 0 ? (
        <Section
          id="actions"
          title="Co warto zrobić"
          icon={<CheckIcon size={16} />}
          count={report.actions.length}
          open={open.actions}
          onToggle={toggle("actions")}
        >
          <Actions
            actions={report.actions}
            partners={report.partners}
            sources={report.sources}
            expandedId={expandedActionId}
            onExpand={onExpandAction}
            onShow={onShowAction}
          />
        </Section>
      ) : null}

      {report.partners.length > 0 ? (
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
          title="Miejsca narażone"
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
        title="Woda w ostatnich 10 latach"
        icon={<DropIcon size={16} />}
        open={open.water}
        onToggle={toggle("water")}
      >
        <WaterSection water={report.water} sources={report.sources} />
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
