from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

router = APIRouter(tags=["demo"])

DEMO_PARCEL_ID = "260305_5.0022.271/2"

type Longitude = Annotated[float, Field(ge=-180, le=180)]
type Latitude = Annotated[float, Field(ge=-90, le=90)]
type Position = tuple[Longitude, Latitude]
type LinearRing = Annotated[tuple[Position, ...], Field(min_length=4)]
type NonNegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
type SlopeDegrees = Annotated[float, Field(ge=0, le=90)]
type StormDepth = Literal[20, 35, 50]


class DemoModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class GeoJsonPolygon(DemoModel):
    type: Literal["Polygon"]
    coordinates: Annotated[tuple[LinearRing, ...], Field(min_length=1)]

    @field_validator("coordinates")
    @classmethod
    def require_closed_rings(cls, rings: tuple[LinearRing, ...]) -> tuple[LinearRing, ...]:
        if any(ring[0] != ring[-1] for ring in rings):
            raise ValueError("GeoJSON rings must be closed")
        return rings


class GeoJsonPoint(DemoModel):
    type: Literal["Point"]
    coordinates: Position


class DemoParcel(DemoModel):
    id: Literal["260305_5.0022.271/2"]
    municipality: str
    cadastral_district: str
    area_ha: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    geometry: GeoJsonPolygon
    source_url: HttpUrl


class ModeledStormRunoffDepth(DemoModel):
    rainfall_mm: StormDepth
    runoff_mm: NonNegative


class ModeledStormRunoffVolume(DemoModel):
    rainfall_mm: StormDepth
    runoff_m3: NonNegative


class TerrainCandidate(DemoModel):
    id: Literal["P1", "P2", "P3"]
    geometry: GeoJsonPoint
    relationship_to_parcel: Literal["outside"]
    contributing_area_ha: NonNegative
    local_slope_degrees: SlopeDegrees
    storm_runoff: tuple[ModeledStormRunoffVolume, ...]


class TerrainSource(DemoModel):
    name: str
    tile_id: str
    survey_date: date
    resolution_m: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    source_url: HttpUrl


class ModeledDepressions(DemoModel):
    area_m2: NonNegative
    volume_m3: NonNegative
    max_depth_m: NonNegative


class DemoTerrain(DemoModel):
    evidence_type: Literal["modeled"]
    source: TerrainSource
    mean_slope_degrees: SlopeDegrees
    upslope_contributing_area_ha: NonNegative
    closed_depressions_in_parcel: ModeledDepressions
    storm_runoff_method: Literal["SCS-CN"]
    curve_number: Annotated[int, Field(gt=0, le=100)]
    storm_runoff: tuple[ModeledStormRunoffDepth, ...]
    candidates: tuple[TerrainCandidate, TerrainCandidate, TerrainCandidate]


class DemoReport(DemoModel):
    mode: Literal["demo"]
    water_deficit_status: Literal["unavailable"]
    parcel: DemoParcel
    terrain: DemoTerrain
    limitations: Annotated[tuple[str, ...], Field(min_length=1)]


class DemoTerrainEvidence(DemoModel):
    status: Literal["available"]
    evidence_type: Literal["modeled"]


class DemoWaterDeficitEvidence(DemoModel):
    status: Literal["unavailable"]
    reason: Annotated[str, Field(min_length=1)]


class DemoRecommendationsEvidence(DemoModel):
    status: Literal["not_generated"]
    reason: Annotated[str, Field(min_length=1)]


class DemoReportEvidence(DemoModel):
    terrain: DemoTerrainEvidence
    water_deficit: DemoWaterDeficitEvidence
    recommendations: DemoRecommendationsEvidence


class DemoPartialReport(DemoReport):
    evidence: DemoReportEvidence


class DemoReportNotFound(DemoModel):
    detail: str


DEMO_NOT_FOUND_RESPONSE: dict[int | str, dict[str, object]] = {
    404: {
        "description": "Działka nie jest dostępna w demonstracji.",
        "model": DemoReportNotFound,
    }
}


def _load_demo_report(parcel_id: str) -> DemoReport:
    if parcel_id != DEMO_PARCEL_ID:
        raise HTTPException(status_code=404, detail="Ta działka nie jest dostępna w demonstracji.")
    fixture = Path(__file__).with_name("demo_data") / "zakrzow.json"
    return DemoReport.model_validate_json(fixture.read_bytes())


@router.get(
    "/demo/report",
    operation_id="getDemoReport",
    responses=DEMO_NOT_FOUND_RESPONSE,
)
def get_demo_report(parcel_id: str = DEMO_PARCEL_ID) -> DemoReport:
    """Return the archived terrain example for the single supported demonstration parcel."""
    return _load_demo_report(parcel_id)


@router.get(
    "/demo/partial-report",
    operation_id="getDemoPartialReport",
    responses=DEMO_NOT_FOUND_RESPONSE,
)
def get_demo_partial_report(parcel_id: str = DEMO_PARCEL_ID) -> DemoPartialReport:
    """Return the archived example with the evidence available for each report section."""
    report = _load_demo_report(parcel_id)
    evidence = DemoReportEvidence(
        terrain=DemoTerrainEvidence(status="available", evidence_type=report.terrain.evidence_type),
        water_deficit=DemoWaterDeficitEvidence(
            status=report.water_deficit_status,
            reason=(
                "Ten przykład zawiera archiwalny model terenu. "
                "Brakuje danych o uprawie oraz danych do oceny bieżącego "
                "i wieloletniego niedoboru wody."
            ),
        ),
        recommendations=DemoRecommendationsEvidence(
            status="not_generated",
            reason="Zalecenia wymagają oceny niedoboru wody, której brakuje w tym przykładzie.",
        ),
    )
    return DemoPartialReport(**report.model_dump(), evidence=evidence)
