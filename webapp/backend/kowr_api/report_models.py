"""HTTP contract of the live parcel report.

The report is written for a farmer: every block leads with a plain-language conclusion
(`title`, `text`) and keeps the numbers that justify it in `why` (an `Explanation`),
which the interface shows only on request. Numbers inside `Fact.value` are already
formatted in Polish (decimal comma, unit), so the frontend never formats raw values.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- GeoJSON (WGS84)

GeometryType = Literal[
    "Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"
]


class Geometry(ApiModel):
    """GeoJSON geometry in WGS84, coordinates as [lon, lat]."""

    type: GeometryType
    coordinates: list[Any]


class Feature(ApiModel):
    type: Literal["Feature"] = "Feature"
    geometry: Geometry
    properties: dict[str, str | float | int | bool | None] = Field(default_factory=dict)


class FeatureCollection(ApiModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature]


# --------------------------------------------------------------------------- shared blocks

Tone = Literal["good", "info", "warning", "alert"]
Level = Literal["low", "medium", "high"]

CropCode = Literal[
    "winter_wheat",
    "winter_rapeseed",
    "spring_barley",
    "maize",
    "potato",
    "sugar_beet",
    "grassland",
]


class Crop(ApiModel):
    code: CropCode
    label: str


class Fact(ApiModel):
    """One number behind a conclusion, e.g. label 'Zlewnia', value '8,8 ha'."""

    label: str
    value: str


class Explanation(ApiModel):
    """'Skąd to wiemy?': shown collapsed under every conclusion."""

    summary: str
    facts: list[Fact]
    method: str
    source_ids: list[str]


# --------------------------------------------------------------------------- parcel

Position = tuple[float, float]


class ParcelSummary(ApiModel):
    id: str = Field(description="TERYT parcel id, e.g. 260305_5.0022.271/2")
    number: str = Field(description="Parcel number within the precinct, e.g. 271/2")
    precinct: str = Field(description="Obręb ewidencyjny")
    commune: str = Field(description="Gmina")
    county: str = Field(description="Powiat")
    voivodeship: str = Field(description="Województwo")
    area_ha: Annotated[float, Field(ge=0)]
    geometry: Geometry
    centroid: Position = Field(description="[lon, lat]")


# --------------------------------------------------------------------------- report sections


class Finding(ApiModel):
    """A headline conclusion ('Najważniejsze'). 3-5 per report, most important first."""

    id: str
    tone: Tone
    title: str
    text: str
    why: Explanation
    layer_ids: list[str] = Field(default_factory=list)


ActionKind = Literal["pond", "weir", "windbreak", "depression", "soil", "drainage"]


class Action(ApiModel):
    """A concrete thing to do, ranked by benefit for the farmer."""

    id: str = Field(description="Short map label, e.g. P1, Z2, W")
    kind: ActionKind
    priority: Annotated[int, Field(ge=1)]
    title: str
    where: str = Field(description="Plain location, e.g. 'na działce sąsiada 271/5'")
    benefit: str = Field(description="Plain effect, e.g. 'zatrzyma ok. 520 m³ wody po ulewie'")
    effort: Level
    permits: list[str] = Field(default_factory=list)
    location: Geometry | None = None
    in_own_parcel: bool
    on_parcel_id: str | None = None
    partner_ids: list[str] = Field(default_factory=list)
    why: Explanation
    layer_ids: list[str] = Field(default_factory=list)


PartnerKind = Literal["neighbour", "road_manager", "forest", "railway", "water_authority", "kowr"]


class Partner(ApiModel):
    """Someone worth talking to, because the best solution lies on or crosses their land."""

    id: str
    kind: PartnerKind
    name: str = Field(description="e.g. 'Właściciel działki 271/5' or 'Zarząd drogi gminnej'")
    parcel_id: str | None = None
    reason: str
    action_ids: list[str] = Field(default_factory=list)
    geometry: Geometry | None = None


RiskKind = Literal["erosion", "waterlogging", "drying", "wind", "inflow", "drought"]


class Risk(ApiModel):
    """A place or condition on the parcel that is exposed ('Miejsca narażone')."""

    id: str
    kind: RiskKind
    level: Level
    title: str
    text: str
    share_of_parcel_pct: Annotated[float, Field(ge=0, le=100)] | None = None
    why: Explanation
    layer_ids: list[str] = Field(default_factory=list)


SeasonRating = Literal["wet", "normal", "dry", "very_dry"]


class SeasonWater(ApiModel):
    year: int
    partial: bool = Field(description="True when the season is cut at the analysis date")
    rain_mm: float
    et0_mm: float
    balance_mm: float = Field(description="Climatic water balance: rain minus ET0")
    crop_deficit_mm: float = Field(description="Water the crop missed (ETc - ETa)")
    stress_days: int
    rating: SeasonRating


class SoilInfo(ApiModel):
    complex_code: str | None
    complex_name: str | None
    soil_type: str | None
    water_capacity: Level | None = Field(description="How much water the soil can hold")
    awc_mm: float | None
    plain: str


class WaterHistory(ApiModel):
    """Last 10 growing seasons for the chosen crop (meteo + soil)."""

    status: Literal["available", "unavailable"]
    crop: CropCode
    summary: str
    seasons: list[SeasonWater]
    dry_seasons: int
    soil: SoilInfo | None
    stations: list[str]
    why: Explanation
    omitted_season_years: list[int] = Field(default_factory=list)
    assessment_unavailable_reason: str | None = None


LayerGroup = Literal["water", "retention", "risk", "context"]


class LayerStyle(ApiModel):
    kind: Literal["line", "fill", "point"]
    color: str
    weight: float | None = None
    fill_opacity: float | None = None
    dash: str | None = None


class MapLayer(ApiModel):
    id: str
    title: str = Field(description="Plain name, e.g. 'Którędy spływa woda'")
    description: str
    group: LayerGroup
    visible: bool
    style: LayerStyle
    data: FeatureCollection


class Source(ApiModel):
    id: str
    name: str
    provider: str
    url: str
    data_date: str = Field(description="Date or range of the data used, e.g. '2023-05-09'")
    used_for: str


class ParcelReport(ApiModel):
    parcel: ParcelSummary
    analysis_date: date
    crop: CropCode
    generated_at: datetime
    headline: str = Field(description="One sentence: the most important conclusion")
    findings: list[Finding]
    water: WaterHistory
    actions: list[Action]
    partners: list[Partner]
    risks: list[Risk]
    layers: list[MapLayer]
    sources: list[Source]
    limitations: list[str]
    compute_seconds: float


class ReportPending(ApiModel):
    status: Literal["processing"]
    message: str
    retry_after_seconds: int = Field(gt=0)
    partial_report: ParcelReport | None


class ApiError(ApiModel):
    detail: str


class ParameterError(ApiModel):
    type: str
    loc: list[str | int]
    msg: str
    input: Any = None
    ctx: dict[str, Any] | None = None


class ReportValidationError(ApiModel):
    detail: str | list[ParameterError]
