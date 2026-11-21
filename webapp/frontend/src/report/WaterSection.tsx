import type { Level, Source, WaterHistory } from "../api/types";
import { LeafIcon } from "../ui/icons";
import { WaterChart } from "./WaterChart";
import { Why } from "./Why";

const capacityLabels: Record<Level, string> = {
  low: "słabo trzyma wodę",
  medium: "średnio trzyma wodę",
  high: "dobrze trzyma wodę",
};

interface WaterSectionProps {
  water: WaterHistory;
  sources: Source[];
}

export function WaterSection({ water, sources }: WaterSectionProps) {
  const omitted = water.omitted_season_years ?? [];
  const seasons = [...water.seasons].sort((a, b) => a.year - b.year);
  return (
    <div className="water">
      <p className="lead">{water.summary}</p>
      {water.status === "available" && seasons.length > 0 ? (
        <WaterChart seasons={seasons} />
      ) : null}
      {omitted.length > 0 ? (
        <p className="muted">
          Niepełne dane dla sezonów: {omitted.join(", ")}.
        </p>
      ) : null}
      {water.soil ? (
        <div className="soil">
          <span className="kind-icon" aria-hidden="true">
            <LeafIcon />
          </span>
          <div>
            <h3 className="card-title">
              Gleba
              {water.soil.water_capacity ? (
                <span
                  className={`level level-soil-${water.soil.water_capacity}`}
                >
                  {capacityLabels[water.soil.water_capacity]}
                </span>
              ) : null}
            </h3>
            <p className="card-text">{water.soil.plain}</p>
          </div>
        </div>
      ) : null}
      <Why
        why={{
          ...water.why,
          facts: [
            ...water.why.facts,
            ...(water.soil?.complex_name
              ? [
                  {
                    label: "Kompleks glebowy",
                    value: [water.soil.complex_code, water.soil.complex_name]
                      .filter(Boolean)
                      .join(" – "),
                  },
                ]
              : []),
            ...(water.soil?.soil_type
              ? [{ label: "Rodzaj gleby", value: water.soil.soil_type }]
              : []),
            ...(water.stations.length > 0
              ? [{ label: "Stacje pogodowe", value: water.stations.join(", ") }]
              : []),
          ],
        }}
        sources={sources}
      />
    </div>
  );
}
