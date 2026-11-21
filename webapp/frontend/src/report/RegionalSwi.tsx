import { useId } from "react";
import type { ParcelReport } from "../api/types";
import { formatDate, formatNumber } from "../lib/format";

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

function describeChange(swi: AvailableSwi): string {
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
    return `${formatDate(earlier.observed_date)} – ${formatDate(swi.observed_date)}: ${value}. ${band.name}.`;
  }
  return "Do porównania zmian potrzebne są dwa odczyty tego samego wskaźnika.";
}

export function RegionalSwi({ swi }: { swi: Swi }) {
  const titleId = useId();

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
          <p className="card-text">{describeChange(swi)}</p>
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
