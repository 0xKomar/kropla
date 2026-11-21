import { useId, useState } from "react";
import type { SeasonRating, SeasonWater } from "../api/types";
import { formatNumber, ratingLabels } from "../lib/format";

interface WaterChartProps {
  seasons: SeasonWater[];
}

const WIDTH = 360;
const HEIGHT = 190;
const PLOT = { left: 34, right: 6, top: 24, bottom: 26 };
const ratings: SeasonRating[] = ["wet", "normal", "dry", "very_dry"];

/** Friendly axis ticks (at most 4 steps) covering the value, always starting at 0. */
export function niceTicks(value: number): number[] {
  const target = Math.max(value, 1) * 1.05;
  const step =
    [5, 10, 20, 25, 50, 100, 200, 250, 500].find((s) => target / s <= 4) ??
    1000;
  const count = Math.ceil(target / step);
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

/** Bar with 4 px rounded top corners, anchored to the baseline. */
function barPath(x: number, y: number, width: number, height: number): string {
  const r = Math.min(4, width / 2, height);
  const bottom = y + height;
  return [
    `M${x},${bottom}`,
    `V${y + r}`,
    `Q${x},${y} ${x + r},${y}`,
    `H${x + width - r}`,
    `Q${x + width},${y} ${x + width},${y + r}`,
    `V${bottom}`,
    "Z",
  ].join(" ");
}

function describeSeason(season: SeasonWater): string {
  const label = `${season.year}: ${ratingLabels[season.rating].toLowerCase()}`;
  const missing =
    season.crop_deficit_mm >= 1
      ? `brakło ${formatNumber(season.crop_deficit_mm)} mm wody`
      : "wody nie brakowało";
  const partial = season.partial ? " (sezon jeszcze trwa)" : "";
  return `${label}, ${missing}${partial}`;
}

/** One bar per season: how much water the crop missed, coloured by the season's rating. */
export function WaterChart({ seasons }: WaterChartProps) {
  const [active, setActive] = useState<number | null>(null);
  const patternId = useId().replace(/:/g, "");
  const ticks = niceTicks(
    Math.max(0, ...seasons.map((s) => s.crop_deficit_mm)),
  );
  const max = ticks[ticks.length - 1] ?? 1;
  const plotWidth = WIDTH - PLOT.left - PLOT.right;
  const plotHeight = HEIGHT - PLOT.top - PLOT.bottom;
  const slot = plotWidth / Math.max(1, seasons.length);
  const barWidth = Math.min(24, slot * 0.62);
  const y = (value: number) => PLOT.top + plotHeight * (1 - value / max);
  const activeSeason = active === null ? null : seasons[active];
  const showPartial = seasons.some((s) => s.partial);

  return (
    <figure className="water-chart">
      <div className="chart-frame">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`Ile wody brakowało uprawie w kolejnych sezonach. ${seasons.map(describeSeason).join("; ")}.`}
        >
          <defs>
            <pattern
              id={patternId}
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect width="6" height="6" className="hatch-bg" />
              <line x1="0" y1="0" x2="0" y2="6" className="hatch-line" />
            </pattern>
          </defs>
          {ticks.map((tick) => (
            <g key={tick} className="grid">
              <line
                x1={PLOT.left}
                x2={WIDTH - PLOT.right}
                y1={y(tick)}
                y2={y(tick)}
              />
              <text x={PLOT.left - 6} y={y(tick) + 3.5} textAnchor="end">
                {formatNumber(tick)}
              </text>
            </g>
          ))}
          <text
            className="axis-unit"
            x={PLOT.left - 6}
            y={PLOT.top - 12}
            textAnchor="end"
          >
            mm
          </text>
          {seasons.map((season, index) => {
            const value = Math.max(season.crop_deficit_mm, max * 0.015);
            const x = PLOT.left + slot * index + (slot - barWidth) / 2;
            const top = y(value);
            const height = PLOT.top + plotHeight - top;
            return (
              // biome-ignore lint/a11y/useSemanticElements: an SVG group cannot be a <button>.
              <g
                key={season.year}
                className={`bar-group${active === index ? " is-active" : ""}`}
                tabIndex={0}
                role="button"
                aria-label={describeSeason(season)}
                onMouseEnter={() => setActive(index)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(index)}
                onBlur={() => setActive(null)}
              >
                <rect
                  className="bar-hit"
                  x={PLOT.left + slot * index}
                  y={PLOT.top}
                  width={slot}
                  height={plotHeight + PLOT.bottom}
                />
                <path
                  className={`bar rating-${season.rating}`}
                  d={barPath(x, top, barWidth, height)}
                />
                {season.partial ? (
                  <path
                    d={barPath(x, top, barWidth, height)}
                    fill={`url(#${patternId})`}
                    className="bar-partial"
                  />
                ) : null}
                <text
                  className="bar-year"
                  x={x + barWidth / 2}
                  y={HEIGHT - 8}
                  textAnchor="middle"
                >
                  {`’${String(season.year).slice(-2)}`}
                </text>
              </g>
            );
          })}
          <line
            className="baseline"
            x1={PLOT.left}
            x2={WIDTH - PLOT.right}
            y1={PLOT.top + plotHeight}
            y2={PLOT.top + plotHeight}
          />
        </svg>
        <p className="chart-readout" aria-live="polite">
          {activeSeason
            ? describeSeason(activeSeason)
            : "Wyższy słupek – więcej wody zabrakło uprawie."}
        </p>
      </div>
      <figcaption className="legend">
        {ratings.map((rating) => (
          <span key={rating} className="legend-item">
            <span className={`swatch rating-${rating}`} aria-hidden="true" />
            {ratingLabels[rating]}
          </span>
        ))}
        {showPartial ? (
          <span className="legend-item">
            <span className="swatch swatch-partial" aria-hidden="true" />
            Sezon w toku
          </span>
        ) : null}
      </figcaption>
      <div className="visually-hidden">
        <table>
          <caption>Woda w kolejnych sezonach</caption>
          <thead>
            <tr>
              <th scope="col">Sezon</th>
              <th scope="col">Ocena</th>
              <th scope="col">Brak wody (mm)</th>
              <th scope="col">Opady (mm)</th>
              <th scope="col">Dni stresu</th>
            </tr>
          </thead>
          <tbody>
            {seasons.map((season) => (
              <tr key={season.year}>
                <th scope="row">
                  {season.year}
                  {season.partial ? " (w toku)" : ""}
                </th>
                <td>{ratingLabels[season.rating]}</td>
                <td>{formatNumber(season.crop_deficit_mm)}</td>
                <td>{formatNumber(season.rain_mm)}</td>
                <td>{season.stress_days}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
