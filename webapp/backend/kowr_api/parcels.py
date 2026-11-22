"""Live parcel lookup (ULDK) and the parcel water report."""

import logging
import math
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from kowr_api import analysis_runner, uldk, uldk_transport
from kowr_api.report_builder import build_report, crop_list
from kowr_api.report_models import (
    ApiError,
    Crop,
    CropCode,
    Geometry,
    ParcelReport,
    ParcelSummary,
    ReportPending,
    ReportValidationError,
    TerrainMode,
)

router = APIRouter(tags=["parcels"])
log = logging.getLogger(__name__)

ERRORS: dict[int | str, dict[str, object]] = {
    404: {"model": ApiError, "description": "Nie znaleziono działki."},
    422: {"description": "Błędne parametry."},
    502: {"model": ApiError, "description": "Źródło danych nie odpowiada."},
}
LOOKUP_ERRORS = {
    **ERRORS,
    503: {"model": ApiError, "description": "Usługa GUGiK jest chwilowo niedostępna."},
    504: {"model": ApiError, "description": "Upłynął czas wyszukiwania działki."},
}
HISTORY_YEARS = 10
POLL_INTERVAL_S = 3
MAX_COMBINED_PARCELS = 10
COMBINED_REPORT_ID = "combined"


def _summary(p: uldk.Parcel) -> ParcelSummary:
    lon, lat = p.centroid
    return ParcelSummary(
        id=p.id,
        number=p.number,
        precinct=p.precinct,
        commune=p.commune,
        county=p.county,
        voivodeship=p.voivodeship,
        area_ha=round(p.area_ha, 4),
        geometry=Geometry.model_validate(p.geometry()),
        centroid=(lon, lat),
    )


@router.get("/crops", operation_id="listCrops")
def list_crops() -> list[Crop]:
    return crop_list()


@router.get("/parcels/at", operation_id="getParcelAt", responses=LOOKUP_ERRORS)
def get_parcel_at(
    lon: Annotated[float, Query(ge=14, le=24.5)], lat: Annotated[float, Query(ge=49, le=55)]
) -> ParcelSummary:
    try:
        parcel = uldk.at_point(lon, lat)
    except uldk.UldkError as e:
        log.warning("ULDK at %s,%s: %s", lon, lat, e)
        raise HTTPException(status_code=e.status, detail=uldk_transport.DETAILS[e.status]) from e
    if parcel is None:
        raise HTTPException(status_code=404, detail="W tym miejscu nie ma działki ewidencyjnej.")
    summary = _summary(parcel)
    analysis_runner.remember_parcel(parcel)
    return summary


@router.get("/parcels/search", operation_id="searchParcel", responses=LOOKUP_ERRORS)
def search_parcel(q: Annotated[str, Query(min_length=3, max_length=80)]) -> ParcelSummary:
    """Full TERYT id (e.g. 260305_5.0022.271/2) or precinct name and number
    (e.g. 'Zakrzów 271/2'), optionally with the gmina in any order ('Zakrzów Skalbmierz 271/2').
    When the name and number match parcels in several gminas the answer is 404 with the list."""
    try:
        parcel = uldk.search(q)
    except uldk.AmbiguousParcel as e:
        places = ", ".join(sorted({f"{p.precinct} (gm. {p.commune})" for p in e.candidates}))
        example = e.candidates[0]
        raise HTTPException(
            status_code=404,
            detail=f"Działek o tym numerze jest kilka: {places}. Dopisz nazwę gminy, np. "
            f"„{example.precinct} {example.commune} {example.number}”, albo podaj pełny "
            "identyfikator działki.",
        ) from e
    except uldk.UldkError as e:
        log.warning("ULDK search %r: %s", q, e)
        raise HTTPException(status_code=e.status, detail=uldk_transport.DETAILS[e.status]) from e
    if parcel is None:
        raise HTTPException(
            status_code=404,
            detail="Nie znaleziono działki. Podaj pełny identyfikator (np. 260305_5.0022.271/2) "
            "albo nazwę obrębu i numer działki (np. Zakrzów 271/2).",
        )
    summary = _summary(parcel)
    analysis_runner.remember_parcel(parcel)
    return summary


def earliest_date(today: date) -> date:
    try:
        return today.replace(year=today.year - HISTORY_YEARS)
    except ValueError:  # 29 February
        return today.replace(year=today.year - HISTORY_YEARS, day=28)


@router.get(
    "/report",
    operation_id="getParcelReport",
    response_model=ParcelReport,
    responses={
        **ERRORS,
        202: {"model": ReportPending, "description": "Analiza jest w toku."},
        422: {"model": ReportValidationError, "description": "Błędne parametry analizy."},
        500: {"model": ApiError, "description": "Błąd uruchomienia analizy."},
        503: {"model": ApiError, "description": "Limit równoległych analiz."},
        504: {"model": ApiError, "description": "Przekroczono limit czasu analizy."},
    },
)
def get_report(
    response: Response,
    parcel_id: Annotated[
        str,
        Query(min_length=3, max_length=80, description="TERYT albo 'combined' dla wielu działek"),
    ],
    crop: CropCode = "winter_wheat",
    analysis_date: Annotated[date | None, Query(alias="date")] = None,
    terrain_mode: TerrainMode = "overview",
    parcel_ids: Annotated[list[str] | None, Query(max_length=MAX_COMBINED_PARCELS)] = None,
) -> ParcelReport | Response:
    parcel_id = parcel_id.strip()
    combined: tuple[str, ...] | None = None
    if parcel_id == COMBINED_REPORT_ID:
        ids = [item.strip() for item in (parcel_ids or [])]
        if (
            len(ids) < 2
            or len(ids) != len(set(ids))
            or any(len(item) > 80 or not uldk.TERYT_RE.fullmatch(item) for item in ids)
        ):
            raise HTTPException(
                status_code=422,
                detail="Wybierz od 2 do 10 różnych działek i podaj ich pełne identyfikatory.",
            )
        combined = tuple(sorted(ids))
        parcel_id = combined[0]
    elif parcel_ids is not None or not uldk.TERYT_RE.fullmatch(parcel_id):
        raise HTTPException(status_code=422, detail="Podaj pełny identyfikator działki.")
    today = date.today()
    day = analysis_date or today
    if day > today:
        raise HTTPException(status_code=422, detail="Data analizy nie może być z przyszłości.")
    if day < earliest_date(today):
        raise HTTPException(
            status_code=422,
            detail=f"Data analizy musi przypadać w ostatnich {HISTORY_YEARS} latach "
            f"(od {earliest_date(today).isoformat()}).",
        )
    try:
        result = (
            analysis_runner.run_report(parcel_id, day, crop, terrain_mode, combined)
            if combined is not None
            else analysis_runner.run_report(parcel_id, day, crop, terrain_mode)
        )
    except analysis_runner.AnalysisError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from e
    if isinstance(result, analysis_runner.PendingAnalysis):
        partial = None
        if result.partial is not None:
            try:
                partial = build_report(result.partial, result.elapsed_s)
            except (TypeError, ValueError, KeyError):
                log.exception("Partial terrain snapshot could not be read for %s", parcel_id)
        pending = ReportPending(
            status="processing",
            message="Analiza trwa. Możesz obejrzeć dostępne dane albo poczekać na pełny raport.",
            retry_after_seconds=POLL_INTERVAL_S,
            partial_report=partial,
        )
        return JSONResponse(
            pending.model_dump(mode="json"),
            status_code=202,
            headers={"Retry-After": str(POLL_INTERVAL_S)},
        )
    raw, seconds = result
    try:
        report = build_report(raw, seconds)
        response.headers["Server-Timing"] = _server_timing(raw, seconds)
        return report
    except Exception as e:
        log.exception("report builder failed for %s", parcel_id)
        raise HTTPException(
            status_code=502, detail="Nie udało się złożyć raportu z pobranych danych."
        ) from e


def _server_timing(raw: dict[str, object], elapsed_s: float) -> str:
    timing = raw.get("timing_s")
    durations: dict[str, object] = {"report": elapsed_s}
    if isinstance(timing, dict):
        durations.update(
            (name, timing.get(key))
            for name, key in (
                ("startup", "startup"),
                ("model", "total"),
                ("terrain_import", "terrain_import"),
                ("terrain", "terrain"),
                ("risk", "risk"),
                ("layers", "layers"),
                ("pond_relations", "pond_relations"),
                ("weather_wait", "wait_water_soil_wind"),
                ("bdot", "bdot_prepare"),
                ("water", "water_including_soil_wait"),
                ("soil_map", "soil_map"),
                ("soilgrids", "soilgrids"),
                ("imgw_daily", "imgw_daily"),
                ("imgw_hourly", "wind"),
                ("neighbours", "neighbours"),
                ("swi", "regional_swi"),
            )
        )
        terrain = timing.get("terrain_detail")
        if isinstance(terrain, dict):
            durations["nmt"] = terrain.get("dem")
            durations["flow"] = terrain.get("flow")
    return ", ".join(
        f"{name};dur={value * 1000:.1f}"
        for name, value in durations.items()
        if isinstance(value, (float, int))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )
