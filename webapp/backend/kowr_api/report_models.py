"""HTTP contract of the live parcel report.

The report is written for a farmer: every block leads with a plain-language conclusion
(`title`, `text`) and keeps the numbers that justify it in `why` (an `Explanation`),
which the interface shows only on request. Numbers inside `Fact.value` are already
formatted in Polish (decimal comma, unit), so the frontend never formats raw values.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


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

TerrainMode = Literal["native", "overview"]


CropCode = Literal[
    "winter_wheat",
    "winter_rapeseed",
    "winter_rye",
    "winter_triticale",
    "spring_barley",
    "oats",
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
    parcel_ids: list[str] = Field(
        default_factory=list,
        description="Member parcel IDs when the geometry represents a combined area",
    )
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

FundingStatus = Literal["likely", "check", "unavailable"]
EstimatePeriod = Literal["total", "per_year"]


class Funding(ApiModel):
    """A subsidy or cost-sharing rule that may pay for an action ('Dopłaty').

    `status`: `likely` when the parcel data we have fits the known conditions, `check` when it
    depends on things we cannot see (ownership, farm size, membership in a water company),
    `unavailable` when no instrument covers the action (said honestly).
    """

    program: str = Field(description="Instrument code, e.g. 'PS WPR I.10.4'")
    title: str = Field(description="Farmer wording of the subsidy")
    status: FundingStatus
    reason: str = Field(description="Why this status, in plain Polish")
    rate: str | None
    cap: str | None
    estimate_pln: Annotated[float, Field(ge=0)] | None
    estimate_note: str | None = Field(description="How the estimate was computed, assumptions")
    estimate_period: EstimatePeriod | None = Field(
        default=None,
        description="What `estimate_pln` covers: 'total' for the whole programme period "
        "(e.g. planting plus 5 years of premium), 'per_year' for a yearly payment",
    )
    applicant: str | None = Field(description="Who files the application")
    conditions: list[str] = Field(default_factory=list)
    source_url: str
    as_of: str = Field(description="Date the subsidy facts were checked, e.g. '2026-11-21'")


class BackwaterParcel(ApiModel):
    parcel_id: str
    number: str
    length_m: float = Field(ge=0)


WeirProcedure = Literal["none", "consent", "permit"]


class Backwater(ApiModel):
    """Where the water held by a weir reaches, and the procedure that follows from it.

    `none`: the backwater stays on the farmer's land, no permit or notification (Prawo wodne
    art. 395 pkt 11); `consent`: it reaches other parcels, whose owners must agree in writing
    first; `permit`: natural watercourse, a water-law permit is needed."""

    height_m: float = Field(gt=0)
    length_m: float = Field(ge=0)
    own_m: float = Field(ge=0)
    neighbours: list[BackwaterParcel] = Field(default_factory=list)
    unattributed_m: float = Field(ge=0, description="Backwater on parcels we could not identify")
    procedure: WeirProcedure
    natural_watercourse: bool
    watercourse_name: str | None = None
    line: Geometry | None = None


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
    funding: list[Funding] = Field(default_factory=list)
    location: Geometry | None = None
    in_own_parcel: bool
    on_parcel_id: str | None = None
    partner_ids: list[str] = Field(default_factory=list)
    why: Explanation
    layer_ids: list[str] = Field(default_factory=list)
    backwater: Backwater | None = None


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


class WaterNow(ApiModel):
    """Root-zone water on the analysis date, from the same daily balance as the seasons."""

    date: date
    in_season: bool
    soil_water_pct: Annotated[float, Field(ge=0, le=100)] = Field(
        description="Plant-available water left in the root zone, % of its capacity"
    )
    stress_threshold_pct: Annotated[float, Field(ge=0, le=100)] = Field(
        description="Below this level the crop closes its stomata (100 % - FAO-56 depletion p)"
    )
    stress_now: bool
    rain_30d_mm: float
    balance_30d_mm: float
    balance_30d_normal_mm: float | None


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
    current: WaterNow | None = None


# --------------------------------------------------------------------------- money


class SeasonMoney(ApiModel):
    year: int
    yield_dt_ha: float
    margin_zl_ha: float = Field(description="Gross margin with area payments, zł/ha")
    loss_pct: float = Field(description="Yield the water shortage took, % of the potential")


MeasureId = Literal["organic_matter", "shelterbelt", "irrigation"]
Verdict = Literal["pays", "uncertain", "loses"]


class MeasureMoney(ApiModel):
    """What one option would have earned on this parcel, season by season, after its costs."""

    id: MeasureId
    title: str
    gain_zl_ha_year: float = Field(description="Mean net gain per hectare and year (central)")
    gain_low_zl_ha_year: float = Field(description="Lowest of yield response x price x soil water")
    gain_high_zl_ha_year: float = Field(
        description="Highest of yield response x price x soil water"
    )
    years_positive: int = Field(ge=0)
    n_years: int = Field(ge=1)
    capex_zl_ha: float = Field(ge=0)
    water_m3_ha_year: float | None = None
    water_m3_ha_year_low: float | None = None
    water_m3_ha_year_high: float | None = None
    verdict: Verdict


class CropOption(ApiModel):
    crop: CropCode
    label: str
    margin_zl_ha_mean: float
    margin_zl_ha_low: float | None = Field(default=None, description="Yield response x price range")
    margin_zl_ha_high: float | None = None
    margin_zl_ha_worst: float
    current: bool


DeficitFactor = Literal["weather", "soil", "crop"]


class DeficitCause(ApiModel):
    factor: DeficitFactor
    label: str
    mm: float = Field(description="Share of the dry-year deficit in mm; negative = helps")


class Economics(ApiModel):
    """Money view of the parcel: past seasons, causes in mm, options and crops ranked."""

    status: Literal["available", "unavailable"]
    reason: str | None = None
    price_zl_dt: float | None = None
    typical_yield_dt_ha: float | None = None
    seasons: list[SeasonMoney] = Field(default_factory=list)
    margin_zl_ha_mean: float | None = None
    margin_zl_ha_low: float | None = Field(
        default=None, description="Lowest mean margin over yield response x price x soil water"
    )
    margin_zl_ha_high: float | None = None
    price_low_zl_dt: float | None = None
    price_high_zl_dt: float | None = None
    margin_zl_ha_worst: float | None = None
    worst_year: int | None = None
    yield_dt_ha_mean: float | None = None
    loss_years: int = 0
    n_years: int = 0
    dry_deficit_mm: float | None = None
    causes: list[DeficitCause] = Field(default_factory=list)
    measures: list[MeasureMoney] = Field(default_factory=list)
    crop_options: list[CropOption] = Field(default_factory=list)
    why: Explanation | None = None


SwiValue = Annotated[float, Field(ge=0, le=100)]
type SwiUnavailableReason = Literal[
    "unconfigured", "cache_unavailable", "outside_coverage", "no_qualified_observation"
]


class RegionalSwiCell(ApiModel):
    id: str
    longitude: Annotated[float, Field(ge=-180, le=180)]
    latitude: Annotated[float, Field(ge=-90, le=90)]
    bounds: tuple[float, float, float, float] = Field(
        description="Cell's west, south, east and north bounds in WGS84 degrees"
    )


class RegionalSwiObservation(ApiModel):
    observed_date: date
    swi010: SwiValue | None
    swi020: SwiValue | None
    qflag010: SwiValue | None
    qflag020: SwiValue | None
    ssf: Literal[1] = Field(description="Copernicus surface-state flag 1 (unfrozen)")

    @model_validator(mode="after")
    def check_quality(self) -> "RegionalSwiObservation":
        if self.swi010 is None and self.swi020 is None:
            raise ValueError("At least one quality-screened index is required")
        if self.swi010 is not None and (self.qflag010 is None or self.qflag010 < 45):
            raise ValueError("T10 requires a quality flag of at least 45%")
        if self.swi020 is not None and (self.qflag020 is None or self.qflag020 < 53):
            raise ValueError("T20 requires a quality flag of at least 53%")
        return self


class RegionalSwiAvailable(RegionalSwiObservation):
    status: Literal["available"]
    requested_date: date
    collection: Literal["swi_europe_1km_daily_v1", "swi_europe_1km_daily_v2"]
    version: str
    source_url: HttpUrl
    cell: RegionalSwiCell
    reason: None = None
    scope: Literal["regional"] = "regional"
    unit: Literal["index_0_to_100"] = "index_0_to_100"
    nominal_resolution_m: Literal[1000] = 1000
    max_age_days: Literal[7] = 7
    recent: list[RegionalSwiObservation] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def check_dates(self) -> "RegionalSwiAvailable":
        days = [row.observed_date for row in self.recent]
        if days != sorted(set(days)):
            raise ValueError("Observations must be in ascending date order without duplicates")
        if any(
            day > self.observed_date
            or not 0 <= (self.requested_date - day).days <= self.max_age_days
            for day in [*days, self.observed_date]
        ):
            raise ValueError("Observations must fall within the requested historical window")
        return self


class RegionalSwiUnavailable(ApiModel):
    status: Literal["unavailable"]
    requested_date: date
    reason: SwiUnavailableReason


RegionalSwi = Annotated[
    RegionalSwiAvailable | RegionalSwiUnavailable, Field(discriminator="status")
]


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
    regional_swi: RegionalSwi | None = None
    terrain_mode: TerrainMode = "native"
    economics: Economics | None = None


class ReportPending(ApiModel):
    status: Literal["processing"]
    message: str
    retry_after_seconds: int = Field(gt=0)
    partial_report: ParcelReport | None


# --------------------------------------------------------------------------- local calls

LocalCallStatus = Literal["open", "upcoming", "closed", "unknown"]
LocalCallLevel = Literal["gmina", "powiat", "wojewodztwo", "kraj"]
LocalCallTopic = Literal[
    "studnia",
    "retencja",
    "deszczowka",
    "spolka_wodna",
    "melioracja",
    "zadrzewienia",
    "nawadnianie",
    "inne",
]


class LocalCall(ApiModel):
    """A subsidy call ('nabór') found automatically on the web for the parcel's area.

    Text fields come from web pages (untrusted, shown as plain text). `status` is computed in
    code from `open_from` / `open_to` and the check date, never taken from the page. Dates,
    `rate` and `cap` are kept only when the code found them in the page text Exa returned.
    """

    title: str
    institution: str | None
    level: LocalCallLevel
    topic: LocalCallTopic
    status: LocalCallStatus
    open_from: date | None
    open_to: date | None
    rate: str | None
    cap: str | None
    eligible: str | None = Field(description="Who can apply, as stated on the page")
    url: str = Field(description="Source page (http or https)")
    published: date | None
    source_domain: str
    evidence: str | None = Field(
        default=None,
        description="Verbatim fragment of the source page (checked in code), up to ~300 chars",
    )
    verified: bool = Field(
        default=False,
        description="True when the shown dates were found in the source page text",
    )


class LocalFunding(ApiModel):
    """'Nabory w twojej okolicy': live search result for the parcel's gmina, powiat and region.

    `status`: `ok` (search ran, `items` may be empty), `disabled` (no search key on this
    server), `error` (search failed, `note` says so in Polish).
    """

    status: Literal["ok", "disabled", "error"]
    checked_at: datetime
    commune: str
    county: str
    voivodeship: str
    items: list[LocalCall]
    note: str | None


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
