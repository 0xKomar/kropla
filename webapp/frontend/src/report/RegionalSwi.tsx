import { useId } from "react";
import type { ParcelReport } from "../api/types";
import { cropFallbackLabels, formatDate, formatNumber } from "../lib/format";

type Swi = NonNullable<ParcelReport["regional_swi"]>;
type AvailableSwi = Extract<Swi, { status: "available" }>;

const unavailable: Record<
  Extract<Swi, { status: "unavailable" }>["reason"],
  string
> = {
  unconfigured: "Brak przygotowanych danych satelitarnych dla tego raportu.",
  cache_unavailable: "Nie udało się odczytać danych satelitarnych.",
  outside_coverage: "Środek działki leży poza przygotowanym zasięgiem danych.",
  no_qualified_observation:
    "Brak odczytu o wymaganej jakości dla daty analizy i 7 poprzednich dni.",
};

const bands = [
  { value: "swi010", quality: "qflag010", name: "Krótszy okres (T10)" },
  { value: "swi020", quality: "qflag020", name: "Dłuższy okres (T20)" },
] as const;

function trend(swi: AvailableSwi) {
  for (const band of [...bands].reverse()) {
    const last = swi[band.value];
    if (last === null) continue;
    const earlier = swi.recent?.find(
      (row) =>
        row.observed_date < swi.observed_date && row[band.value] !== null,
    );
    if (!earlier) continue;
    const first = earlier[band.value];
    if (first === null) continue;
    const change = last - first;
    const value =
      change === 0
        ? "bez zmiany"
        : `${change > 0 ? "+" : ""}${formatNumber(change, 1)} pkt`;
    return {
      change,
      text: `${formatDate(earlier.observed_date)} – ${formatDate(swi.observed_date)}: ${value}. ${band.name}.`,
    };
  }
  return null;
}

function cropContext(report: ParcelReport, change?: number) {
  const crop = cropFallbackLabels[report.crop];
  const now = report.water.current;
  if (
    !now ||
    now.date !== report.analysis_date ||
    report.water.status !== "available"
  )
    return `${crop}: brakuje bilansu uprawy na wybrany dzień. Sam odczyt regionalny nie określa dostępności wody dla korzeni.`;
  if (!now.in_season)
    return `${crop}: data wypada poza modelowanym okresem wegetacji. SWI opisuje wilgotność otoczenia pola.`;
  const status = now.stress_now
    ? "model wskazuje stres wodny"
    : "model nie wskazuje stresu wodnego";
  const context =
    change === undefined
      ? "Brakuje porównywalnych odczytów do oceny zmian w okolicy."
      : change < 0
        ? "W okolicy wilgotność spadała."
        : change > 0
          ? "W okolicy wilgotność rosła."
          : "Wilgotność w okolicy pozostała bez zmian.";
  let implication = "";
  if (change !== undefined && now.stress_now) {
    if (change < 0)
      implication =
        " Spadek SWI jest zgodny z sygnałem niedoboru dla tej uprawy.";
    if (change > 0)
      implication =
        " Wzrost SWI w okolicy nie przesądza jeszcze o poprawie w strefie korzeni na działce.";
  } else if (change !== undefined && change < 0) {
    implication =
      " Pomimo spadku SWI bilans uprawy pozostaje powyżej progu stresu lub na jego granicy.";
  }
  return `${crop}: ${status} przy ${formatNumber(now.soil_water_pct)}% wody dostępnej w strefie korzeni (próg dla uprawy: ${formatNumber(now.stress_threshold_pct)}%). ${context}${implication}`;
}

export function RegionalSwi({ report }: { report: ParcelReport }) {
  const titleId = useId();
  const swi = report.regional_swi;
  if (!swi) return null;
  const comparison = swi.status === "available" ? trend(swi) : null;

  return (
    <section className="regional-swi" aria-labelledby={titleId}>
      <h3 id={titleId} className="card-title">
        Wilgotność w okolicy (SWI)
      </h3>
      {swi.status === "unavailable" ? (
        <p className="card-text">{unavailable[swi.reason]}</p>
      ) : (
        <>
          <p className="card-text">
            Odczyt z {formatDate(swi.observed_date)} · siatka około 1 km. Wyższa
            wartość oznacza względnie wilgotniejsze otoczenie.
          </p>
          <dl className="regional-swi-values">
            {bands.map(({ value, quality, name }) => {
              const index = swi[value];
              const qualityFlag = swi[quality];
              if (index === null || qualityFlag === null) return null;
              return (
                <div key={value}>
                  <dt>{name}</dt>
                  <dd>
                    {formatNumber(index, 1)} / 100 · jakość danych wejściowych{" "}
                    {formatNumber(qualityFlag, 1)}%
                  </dd>
                </div>
              );
            })}
          </dl>
          <p className="card-text">{cropContext(report, comparison?.change)}</p>
          {comparison && <p className="card-text">{comparison.text}</p>}
          <p className="card-text">
            Bilans działki i zalecenia wynikają osobno z modelu opartego na
            danych pogodowych i glebowych oraz analizie terenu.
          </p>
          <a href={swi.source_url} target="_blank" rel="noreferrer">
            Źródło: Copernicus CLMS · wersja {swi.version}
          </a>
        </>
      )}
    </section>
  );
}
