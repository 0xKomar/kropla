import type {
  CropCode,
  Economics,
  MeasureMoney,
  ParcelReport,
  WaterNow,
} from "../api/types";
import {
  formatDate,
  formatGain,
  formatNumber,
  formatThousandsPln,
} from "../lib/format";
import { Why } from "./Why";

interface DashboardProps {
  report: ParcelReport;
  onChangeCrop: (crop: CropCode) => void;
  onOpenMeasures: () => void;
}

/** The farmer's at-a-glance view: water today, what drought costs, what pays. */
export function Dashboard({
  report,
  onChangeCrop,
  onOpenMeasures,
}: DashboardProps) {
  const money =
    report.economics?.status === "available" ? report.economics : null;
  const now =
    report.water.current?.date === report.analysis_date
      ? report.water.current
      : null;
  if (!money && !now) return null;
  return (
    <div className="k-dashboard" data-testid="dashboard">
      {money ? <TopPick money={money} onOpen={onOpenMeasures} /> : null}
      {now ? <WaterGauge now={now} /> : null}
      {money ? (
        <>
          <IncomeCard money={money} />
          <CausesCard money={money} />
          <StatTiles money={money} />
          <MeasuresCard money={money} />
          <CropsCard money={money} onChangeCrop={onChangeCrop} />
          {money.why ? (
            <div className="k-why">
              <Why why={money.why} sources={report.sources} />
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

export function bestMeasure(money: Economics): MeasureMoney | null {
  const paying = (money.measures ?? []).filter(
    (m) => m.verdict !== "loses" && m.gain_zl_ha_year > 0,
  );
  return (
    paying.sort((a, b) => b.gain_zl_ha_year - a.gain_zl_ha_year)[0] ?? null
  );
}

export function TopPick({
  money,
  onOpen,
}: {
  money: Economics;
  onOpen: () => void;
}) {
  const best = bestMeasure(money);
  const betterCrop = (money.crop_options ?? []).find((o) => !o.current);
  const current = (money.crop_options ?? []).find((o) => o.current);
  const cropGain =
    betterCrop && current && money.crop_options?.[0] === betterCrop
      ? betterCrop.margin_zl_ha_mean - current.margin_zl_ha_mean
      : 0;
  const text = best
    ? `${best.title}: ${formatGain(best.gain_zl_ha_year)}/ha rocznie (od ${formatGain(best.gain_low_zl_ha_year)} do ${formatGain(best.gain_high_zl_ha_year)}).`
    : cropGain > 0 && betterCrop
      ? `${betterCrop.label} dałby ${formatGain(cropGain)}/ha rocznie.`
      : "Żadne działanie wodne nie zwraca się tu w pieniądzach.";
  return (
    <section className="k-agent" aria-label="Najlepszy krok">
      <div className="k-agent-row">
        <span className="k-agent-mark" aria-hidden="true">
          <DropMark />
        </span>
        <div>
          <span className="k-unit">Porównanie wieloletnie</span>
          <p className="k-agent-text">{text}</p>
        </div>
      </div>
      <button type="button" className="k-btn k-btn-primary" onClick={onOpen}>
        Zobacz, co się opłaca
      </button>
    </section>
  );
}

function DropMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M12 3.5C14.5 7 18 10.5 18 14.5a6 6 0 0 1-12 0C6 10.5 9.5 7 12 3.5Z"
        fill="var(--k-lime-500)"
        stroke="var(--k-ink)"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const GAUGE_SEGMENTS = 10;

function arcPath(index: number): string {
  // ten segments on a half circle (r 100, centre 130/130), 4° gap between them
  const span = 180 / GAUGE_SEGMENTS;
  const a0 = 180 - index * span - 2;
  const a1 = 180 - (index + 1) * span + 2;
  const point = (deg: number) => {
    const r = (deg * Math.PI) / 180;
    return `${(130 + 100 * Math.cos(r)).toFixed(1)} ${(130 - 100 * Math.sin(r)).toFixed(1)}`;
  };
  return `M${point(a0)} A100 100 0 0 1 ${point(a1)}`;
}

function waterBadge(now: WaterNow): { label: string; tone: string } {
  if (!now.in_season) return { label: "Poza sezonem", tone: "muted" };
  if (now.stress_now || now.soil_water_pct < now.stress_threshold_pct)
    return { label: "Niedobór", tone: "warn" };
  if (now.soil_water_pct < now.stress_threshold_pct + 15)
    return { label: "Na granicy", tone: "warn" };
  return { label: "Dobrze", tone: "good" };
}

export function WaterGauge({ now }: { now: WaterNow }) {
  const value = Math.round(now.soil_water_pct);
  const filled = Math.round((value / 100) * GAUGE_SEGMENTS);
  const badge = waterBadge(now);
  return (
    <section className="k-card" aria-labelledby="k-water-title">
      <div className="k-card-head">
        <h3 className="k-card-title" id="k-water-title">
          Woda w glebie
        </h3>
        <span className={`k-badge k-badge-${badge.tone}`}>{badge.label}</span>
      </div>
      <div className="k-gauge">
        <svg
          viewBox="0 0 260 150"
          role="img"
          aria-label={`Woda w glebie: ${value}% pojemności, próg stresu ${Math.round(now.stress_threshold_pct)}%`}
        >
          <defs>
            <pattern
              id="k-gauge-hatch"
              width="10"
              height="10"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect width="10" height="10" fill="var(--k-lime-500)" />
              <rect width="5" height="10" fill="var(--k-lime-400)" />
            </pattern>
          </defs>
          <g fill="none" strokeWidth="30">
            {Array.from({ length: GAUGE_SEGMENTS }, (_, i) => {
              const on = i < filled;
              const last = i === filled - 1;
              const stroke = !on
                ? "var(--k-ghost)"
                : last
                  ? "url(#k-gauge-hatch)"
                  : i < 2
                    ? "var(--k-lime-300)"
                    : i < 4
                      ? "var(--k-lime-400)"
                      : "var(--k-lime-500)";
              // biome-ignore lint/suspicious/noArrayIndexKey: fixed segments
              return <path key={i} d={arcPath(i)} stroke={stroke} />;
            })}
          </g>
        </svg>
        <span className="k-display k-gauge-value">{value}%</span>
      </div>
      <p className="k-unit">Bilans na {formatDate(now.date)}</p>
      <div className="k-mini-stats">
        <span>
          Deszcz 30 dni <b>{formatNumber(now.rain_30d_mm)} mm</b>
        </span>
        <span>
          Próg stresu <b>{Math.round(now.stress_threshold_pct)}%</b>
        </span>
      </div>
    </section>
  );
}

export function IncomeCard({ money }: { money: Economics }) {
  const seasons = money.seasons ?? [];
  if (seasons.length === 0 || money.margin_zl_ha_mean == null) return null;
  const values = seasons.map((s) => s.margin_zl_ha);
  const top = Math.max(...values, 0);
  const bottom = Math.min(...values, 0);
  const range = top - bottom || 1;
  const worst = money.worst_year;
  const last = seasons[seasons.length - 1]?.year;
  return (
    <section className="k-card" aria-labelledby="k-income-title">
      <div className="k-card-head">
        <h3 className="k-card-title" id="k-income-title">
          Dochód z ha
        </h3>
        <span className="k-number">
          {formatThousandsPln(money.margin_zl_ha_mean)}
        </span>
      </div>
      {money.margin_zl_ha_low != null && money.margin_zl_ha_high != null ? (
        <p className="k-unit k-range">
          od {formatThousandsPln(money.margin_zl_ha_low)} do{" "}
          {formatThousandsPln(money.margin_zl_ha_high)} – zależnie od plonu,
          ceny i gleby
        </p>
      ) : null}
      <div
        className="k-bars"
        role="img"
        aria-label={`Dochód z hektara w ${seasons.length} sezonach: średnio ${formatThousandsPln(money.margin_zl_ha_mean)}, najmniej w ${worst ?? "–"}: ${formatThousandsPln(money.margin_zl_ha_worst ?? 0)}`}
      >
        {seasons.map((s) => {
          const height = (100 * (Math.max(s.margin_zl_ha, 0) - bottom)) / range;
          const tone =
            s.year === worst
              ? "k-hatch-orange"
              : s.year === last
                ? "k-hatch-lime"
                : s.margin_zl_ha < 0
                  ? "k-bar-negative"
                  : "k-hatch-ghost";
          return (
            <span key={s.year} className="k-bars-col" title={`${s.year}`}>
              <span
                className={`k-bars-bar ${tone}`}
                style={{ height: `${Math.max(4, height)}%` }}
              />
            </span>
          );
        })}
      </div>
      <div className="k-axis">
        <span>{seasons[0]?.year}</span>
        {worst ? <span className="k-axis-worst">{worst}</span> : null}
        <span className="k-axis-last">{last}</span>
      </div>
    </section>
  );
}

export function CausesCard({ money }: { money: Economics }) {
  const causes = money.causes ?? [];
  if (causes.length === 0 || money.dry_deficit_mm == null) return null;
  const scale = Math.max(...causes.map((c) => Math.abs(c.mm)), 1);
  return (
    <section className="k-card" aria-labelledby="k-causes-title">
      <div className="k-card-head">
        <h3 className="k-card-title" id="k-causes-title">
          Niedobór w suchym roku
        </h3>
        <span className="k-number">
          {formatNumber(money.dry_deficit_mm)} mm
        </span>
      </div>
      <ul className="k-causes">
        {causes.map((c) => (
          <li key={c.factor}>
            <span className="k-cause-label">{c.label}</span>
            <span className="k-track">
              <span
                className={
                  c.mm < 0
                    ? "k-hatch-blue"
                    : c.factor === causes[0]?.factor
                      ? "k-hatch-orange"
                      : "k-fill-orange-soft"
                }
                style={{ width: `${(100 * Math.abs(c.mm)) / scale}%` }}
              />
            </span>
            <span
              className={c.mm < 0 ? "k-cause-value k-help" : "k-cause-value"}
            >
              {c.mm > 0 ? "+" : c.mm < 0 ? "−" : ""}
              {formatNumber(Math.abs(c.mm))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function StatTiles({ money }: { money: Economics }) {
  if (!money.n_years) return null;
  const worst = (money.seasons ?? []).find((s) => s.year === money.worst_year);
  return (
    <section className="k-tiles" aria-label="Sezony w liczbach">
      <div className="k-tile">
        <span
          className={
            money.loss_years > 0 ? "k-tile-value k-warn-text" : "k-tile-value"
          }
        >
          {money.loss_years} z {money.n_years}
        </span>
        <span className="k-tile-label">Sezony ze stratą plonu ponad 20%</span>
      </div>
      <div className="k-tile">
        <span className="k-tile-value">
          {formatNumber(money.yield_dt_ha_mean ?? 0)} dt
        </span>
        <span className="k-tile-label">Średni plon</span>
      </div>
      <div className="k-tile">
        <span className="k-tile-value">
          {worst ? `${formatNumber(worst.yield_dt_ha)} dt` : "–"}
        </span>
        <span className="k-tile-label">
          Najsłabszy {worst ? worst.year : "rok"}
        </span>
      </div>
    </section>
  );
}

export function MeasuresCard({ money }: { money: Economics }) {
  const measures = money.measures ?? [];
  if (measures.length === 0) return null;
  return (
    <section
      className="k-card"
      id="money-measures"
      aria-labelledby="k-measures-title"
    >
      <div className="k-card-head">
        <h3 className="k-card-title" id="k-measures-title">
          Co się opłaca
        </h3>
        <span className="k-unit">zł/ha rocznie</span>
      </div>
      <ul className="k-measures">
        {measures.map((m) => (
          <li key={m.id} data-verdict={m.verdict}>
            <span className="k-measure-title">{m.title}</span>
            <span
              className="k-years"
              role="img"
              aria-label={`Na plus w ${m.years_positive} z ${m.n_years} sezonów`}
            >
              <span className="k-track k-track-thin">
                <span
                  className="k-hatch-lime"
                  style={{
                    width: `${(100 * m.years_positive) / m.n_years}%`,
                  }}
                />
              </span>
              {m.years_positive}/{m.n_years}
            </span>
            <span
              className={
                m.gain_zl_ha_year > 0
                  ? "k-measure-value k-good-text"
                  : "k-measure-value k-warn-text"
              }
              title={`od ${formatGain(m.gain_low_zl_ha_year)} do ${formatGain(m.gain_high_zl_ha_year)}`}
            >
              {formatGain(m.gain_zl_ha_year)}
              <span className="k-unit k-range">
                {" "}
                (od {formatGain(m.gain_low_zl_ha_year)} do{" "}
                {formatGain(m.gain_high_zl_ha_year)})
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function CropsCard({
  money,
  onChangeCrop,
}: {
  money: Economics;
  onChangeCrop: (crop: CropCode) => void;
}) {
  const options = (money.crop_options ?? []).slice(0, 6);
  if (options.length < 2) return null;
  const top = Math.max(...options.map((o) => Math.abs(o.margin_zl_ha_mean)), 1);
  return (
    <section className="k-card" aria-labelledby="k-crops-title">
      <div className="k-card-head">
        <h3 className="k-card-title" id="k-crops-title">
          Uprawy na tym polu
        </h3>
        <span className="k-unit">zł/ha rocznie</span>
      </div>
      <ul className="k-crops">
        {options.map((o) => (
          <li key={o.crop} data-current={o.current || undefined}>
            <span className="k-crop-label">
              {o.label}
              {o.current ? (
                <span className="k-badge k-badge-muted">Teraz</span>
              ) : null}
            </span>
            <span className="k-track">
              <span
                className={
                  o.current
                    ? "k-hatch-lime"
                    : o.margin_zl_ha_mean < 0
                      ? "k-fill-orange-soft"
                      : "k-fill-lime-soft"
                }
                style={{
                  width: `${(100 * Math.max(o.margin_zl_ha_mean, 0)) / top}%`,
                }}
              />
            </span>
            <span
              className="k-crop-value"
              title={
                o.margin_zl_ha_low != null && o.margin_zl_ha_high != null
                  ? `od ${formatThousandsPln(o.margin_zl_ha_low)} do ${formatThousandsPln(o.margin_zl_ha_high)}`
                  : undefined
              }
            >
              {formatThousandsPln(o.margin_zl_ha_mean)}
              {o.margin_zl_ha_low != null && o.margin_zl_ha_high != null ? (
                <span className="k-unit k-range">
                  {" "}
                  ({formatThousandsPln(o.margin_zl_ha_low)} –{" "}
                  {formatThousandsPln(o.margin_zl_ha_high)})
                </span>
              ) : null}
            </span>
            {o.current ? (
              <span className="k-crop-action" />
            ) : (
              <button
                type="button"
                className="k-btn k-btn-ghost k-crop-action"
                onClick={() => onChangeCrop(o.crop)}
                aria-label={`Przelicz dla: ${o.label}`}
              >
                Przelicz
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
