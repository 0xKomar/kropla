import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import type { ParcelReport } from "../api/types";
import {
  cropFallbackLabels,
  formatDate,
  formatNumber,
  formatGain,
} from "../lib/format";
import type { ParcelPlan } from "../lib/plan";
import type { LocalFundingState } from "./LocalFunding";
import { PrintCover } from "./PrintCover";
import { RegionalSwi } from "./RegionalSwi";
import { SourcesSection } from "./SourcesSection";
import { WaterChart } from "./WaterChart";

export function useParcelPrint() {
  const [printing, setPrinting] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("print");
    const start = () => flushSync(() => setPrinting(true));
    const end = () => setPrinting(false);
    const change = () => setPrinting(media.matches);
    window.addEventListener("beforeprint", start);
    window.addEventListener("afterprint", end);
    media.addEventListener("change", change);
    return () => {
      window.removeEventListener("beforeprint", start);
      window.removeEventListener("afterprint", end);
      media.removeEventListener("change", change);
    };
  }, []);
  async function printParcel() {
    flushSync(() => setPrinting(true));
    const url = document
      .querySelector(".paper .print-map image")
      ?.getAttribute("href");
    if (url) {
      const photo = new Image();
      photo.src = url;
      await photo.decode().catch(() => undefined);
    }
    await document.fonts.ready;
    window.print();
  }
  return { printing, printParcel };
}

export function PrintReport({
  report,
  visibleLayers,
  isDemo,
  plan,
  localFunding,
}: {
  report: ParcelReport;
  visibleLayers: Record<string, boolean>;
  isDemo: boolean;
  plan: ParcelPlan;
  localFunding: LocalFundingState | null;
}) {
  const { parcel, water, economics } = report;
  const members = parcel.parcel_ids ?? [];
  const title =
    members.length > 1
      ? `Wspólny obszar · ${members.length} ${members.length < 5 ? "działki" : "działek"}`
      : `Działka ${parcel.number}${parcel.precinct ? ` · ${parcel.precinct}` : ""}`;
  const district = [parcel.commune && `gm. ${parcel.commune}`, parcel.county]
    .filter(Boolean)
    .join(" · ");
  const now =
    water.current?.date === report.analysis_date ? water.current : null;
  const seasons = [...water.seasons].sort((a, b) => a.year - b.year);
  const calls =
    localFunding?.phase === "loaded" && localFunding.data.status === "ok"
      ? localFunding.data.items
      : [];
  return (
    <article className="paper" aria-label="Raport do wydruku">
      <PrintCover
        report={report}
        visibleLayers={visibleLayers}
        title={title}
        district={district}
        crop={cropFallbackLabels[report.crop]}
        isDemo={isDemo}
        reason={water.assessment_unavailable_reason ?? null}
      />
      <section>
        <h2>Woda na polu</h2>
        <p className="paper-lead">{water.summary}</p>
        <p>
          {now
            ? `Na ${formatDate(now.date)} model wskazuje ${formatNumber(now.soil_water_pct)}% dostępnej wody w strefie korzeni. ${now.in_season ? `Próg stresu dla uprawy: ${formatNumber(now.stress_threshold_pct)}%.` : "Poza modelowanym sezonem uprawy."}`
            : water.assessment_unavailable_reason ||
              "Brak bilansu dla wybranego dnia."}
        </p>
        {water.status === "available" && seasons.length > 0 && (
          <WaterChart seasons={seasons} />
        )}
        {!!water.omitted_season_years?.length && (
          <p>Pominięte sezony: {water.omitted_season_years.join(", ")}.</p>
        )}
        {water.soil && (
          <p>
            <b>Gleba</b> · {water.soil.plain}
          </p>
        )}
        <RegionalSwi report={report} />
      </section>
      {report.findings.length > 0 && (
        <section>
          <h2>Wnioski dla gospodarstwa</h2>
          {report.findings.map((f) => (
            <div className="paper-entry" key={f.id}>
              <h3>{f.title}</h3>
              <p>{f.text}</p>
            </div>
          ))}
        </section>
      )}
      {report.actions.length > 0 && (
        <section>
          <h2>Działania na polu</h2>
          {[...report.actions]
            .sort((a, b) => a.priority - b.priority)
            .map((action) => (
              <div className="paper-entry" key={action.id}>
                <h3>
                  <b>{action.id}</b> {action.title}
                  {plan[action.id] && " · w planie"}
                </h3>
                <p>{action.benefit}</p>
                <small>{action.where}</small>
                {!!action.permits?.length && (
                  <p>Formalności · {action.permits.join(". ")}</p>
                )}
                {action.funding?.map((f) => (
                  <p key={f.program + f.title}>
                    <a href={f.source_url}>{f.title}</a> ·{" "}
                    {f.status === "unavailable"
                      ? "Brak dopłaty dla tego działania."
                      : [f.rate, f.cap, f.estimate_note]
                          .filter(Boolean)
                          .join(" · ") || f.reason}
                  </p>
                ))}
              </div>
            ))}
        </section>
      )}
      {economics?.status === "available" && (
        <section>
          <h2>Opłacalność</h2>
          {economics.margin_zl_ha_mean != null && (
            <p className="paper-lead">
              Średnia nadwyżka bezpośrednia ·{" "}
              {formatNumber(economics.margin_zl_ha_mean)} zł/ha
            </p>
          )}
          {economics.measures?.map((m) => (
            <p className="paper-row" key={m.id}>
              <span>{m.title}</span>
              <strong>{formatGain(m.gain_zl_ha_year)} / ha rocznie</strong>
            </p>
          ))}
        </section>
      )}
      {report.risks.length > 0 && (
        <section>
          <h2>Miejsca narażone</h2>
          {report.risks.map((r) => (
            <div key={r.id} className="paper-entry">
              <h3>{r.title}</h3>
              <p>{r.text}</p>
            </div>
          ))}
        </section>
      )}
      {report.partners.length > 0 && (
        <section>
          <h2>Z kim się dogadać</h2>
          {report.partners.map((p) => (
            <p key={p.id}>
              <b>{p.name}</b> · {p.reason}
            </p>
          ))}
        </section>
      )}
      {calls.length > 0 && (
        <section>
          <h2>Nabory w okolicy</h2>
          {calls.map((c) => (
            <div className="paper-entry" key={c.url + c.title}>
              <h3>
                <a href={c.url}>{c.title}</a>
              </h3>
              <p>
                {[c.institution, c.rate, c.cap].filter(Boolean).join(" · ")}
              </p>
              <small>
                {c.open_to
                  ? `Termin do ${formatDate(c.open_to)}`
                  : "Termin do sprawdzenia"}{" "}
                · {c.source_domain}
              </small>
            </div>
          ))}
        </section>
      )}
      <section>
        <h2>Źródła i ograniczenia</h2>
        <SourcesSection report={report} />
      </section>
    </article>
  );
}
