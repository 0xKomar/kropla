import re
from typing import Any

from kowr_api.report_builder import build_report, num, rain_on, sector8, tankers
from kowr_api.report_models import ParcelReport, RegionalSwiAvailable, RegionalSwiUnavailable
from tests.synthetic import raw_report

JARGON = re.compile(r"\b(D8|SCS|CN|TWI|ET0|ETc|zlewnia|zlewni)\b")


def plain_texts(report: ParcelReport) -> list[str]:
    out = [report.headline]
    out += [t for f in report.findings for t in (f.title, f.text)]
    out += [t for a in report.actions for t in (a.title, a.where, a.benefit)]
    out += [t for r in report.risks for t in (r.title, r.text)]
    out += [p.reason for p in report.partners] + [p.name for p in report.partners]
    out += [report.water.summary] + [layer.title for layer in report.layers]
    return out


def test_report_from_synthetic_raw_is_valid_and_plain() -> None:
    report = build_report(raw_report(), 7.25)

    assert report.parcel.number == "271/2"
    assert report.compute_seconds == 7.2
    assert 3 <= len(report.findings) <= 5
    assert report.findings[0].tone in ("alert", "warning")
    for text in plain_texts(report):
        assert not JARGON.search(text), text
    assert "brakowało wody" in report.headline
    assert report.headline.endswith(".")
    assert not re.search(r"[.!?] [A-ZĄĆĘŁŃÓŚŹŻ]", report.headline)  # one sentence


def test_actions_ranked_with_permits_and_partners() -> None:
    report = build_report(raw_report(), 1.0)
    priorities = [a.priority for a in report.actions]
    assert priorities == list(range(1, len(priorities) + 1))

    pond = next(a for a in report.actions if a.id == "P1")
    assert not pond.in_own_parcel and pond.on_parcel_id == "260305_5.0022.220/2"
    assert "220/2" in pond.where
    assert "beczkowoz" in pond.benefit
    assert any("art. 394" in p for p in pond.permits)
    assert any("1000 m²" in p for p in pond.permits)  # 1 307 m² basin
    assert pond.location is not None and pond.location.type == "Point"

    weir = next(a for a in report.actions if a.id == "Z1")
    assert weir.effort == "low"
    assert any("spółką wodną" in p for p in weir.permits)

    kinds = {p.kind for p in report.partners}
    assert {"neighbour", "road_manager", "forest", "water_authority"} <= kinds
    neighbour = next(p for p in report.partners if p.kind == "neighbour")
    assert neighbour.name == "Właściciel działki 220/2"
    assert neighbour.action_ids == ["P1"]
    assert neighbour.geometry is not None
    road = next(p for p in report.partners if p.kind == "road_manager")
    assert "Skalbmierz" in road.name and "gminną" in road.reason


def test_water_history_and_risks() -> None:
    report = build_report(raw_report(), 1.0)
    water = report.water
    assert water.status == "available"
    assert water.dry_seasons == 5
    assert water.summary.startswith("W 5 z ostatnich 10 sezonów pszenicy ozimej brakowało wody")
    assert "2018" in water.summary
    assert water.seasons[-1].partial
    assert water.soil is not None and water.soil.water_capacity == "high"
    assert "czarnoziem" in (water.soil.soil_type or "")

    risks = {r.kind: r for r in report.risks}
    assert risks["erosion"].level == "high"
    assert risks["erosion"].share_of_parcel_pct == 33.2
    assert risks["drought"].level == "high"
    assert risks["inflow"].level == "high"
    assert "z zachodu" in risks["wind"].title or "z zachodu" in risks["wind"].text
    assert any(f.id == "now" for f in report.findings)


def test_regional_swi_is_separate_from_water_and_actions() -> None:
    raw = raw_report()
    reference = build_report(raw, 1.0)
    raw["regional_swi"] = {
        "status": "available",
        "requested_date": "2026-06-15",
        "observed_date": "2026-06-14",
        "collection": "swi_europe_1km_daily_v2",
        "version": "2.0.1",
        "source_url": "https://example.test/observation.nc",
        "cell": {
            "id": "103:210",
            "longitude": 20.34,
            "latitude": 50.12,
            "bounds": [20.33, 50.11, 20.35, 50.13],
        },
        "swi010": None,
        "swi020": 0,
        "qflag010": 40,
        "qflag020": 97.5,
        "ssf": 1,
        "recent": [
            {
                "observed_date": "2026-06-09",
                "swi010": 75.5,
                "swi020": 70.0,
                "qflag010": 90,
                "qflag020": 91,
                "ssf": 1,
            }
        ],
    }
    report = build_report(raw, 1.0)
    assert report.model_dump(exclude={"regional_swi"}) == reference.model_dump(
        exclude={"regional_swi"}
    )
    assert isinstance(report.regional_swi, RegionalSwiAvailable)
    assert report.regional_swi.swi020 == 0
    assert report.regional_swi.nominal_resolution_m == 1000

    for replacement in (
        {"observed_date": "2026-06-16"},
        {"qflag020": 52.5},
        {"ssf": 2},
        {"requested_date": "2026-06-14"},
    ):
        invalid = build_report({**raw, "regional_swi": {**raw["regional_swi"], **replacement}}, 1.0)
        assert isinstance(invalid.regional_swi, RegionalSwiUnavailable)
        assert invalid.regional_swi.reason == "cache_unavailable"
        assert invalid.water == reference.water
        assert invalid.actions == reference.actions


def test_layers_defaults_and_cleanup() -> None:
    report = build_report(raw_report(), 1.0)
    layers = {layer.id: layer for layer in report.layers}
    assert "risk_drying" not in layers  # empty layers are dropped
    assert layers["parcel"].visible and layers["flow"].visible and layers["ponds"].visible
    assert not layers["roads"].visible
    # only recommended sites stay on the map
    assert [f.properties["id"] for f in layers["ponds"].data.features] == ["P1"]
    # GeometryCollection split into allowed parts, nested props flattened
    road_types = [f.geometry.type for f in layers["roads"].data.features]
    assert road_types == ["LineString", "Point"]
    assert isinstance(layers["roads"].data.features[0].properties["attrs"], str)


def test_unavailable_weather_keeps_report() -> None:
    raw: dict[str, Any] = raw_report(
        water={"status": "unavailable", "seasons": [], "crop": "maize"}
    )
    raw["crop"] = "maize"
    report = build_report(raw, 1.0)
    assert report.water.status == "unavailable"
    assert report.water.seasons == []
    assert "Brak danych pogodowych" in report.water.summary
    assert report.findings
    assert report.actions == []
    assert report.water.assessment_unavailable_reason is not None
    assert any(layer.id == "flow" for layer in report.layers)
    assert not any(r.kind == "drought" for r in report.risks)


def test_incomplete_history_and_unmeasured_wind_do_not_generate_advice() -> None:
    raw = raw_report()
    raw["water"]["seasons"].pop(0)
    raw["water"]["omitted_season_years"] = [2017]
    raw["wind"]["stations"] = []
    report = build_report(raw, 1.0)
    assert report.water.omitted_season_years == [2017]
    assert report.water.seasons and len(report.water.seasons) == 9
    assert report.actions == []
    assert all(risk.kind not in {"wind", "drought"} for risk in report.risks)
    assert all(layer.id not in {"windbreak", "shelter"} for layer in report.layers)


def test_polish_formatting() -> None:
    assert num(1234.5, 1) == "1 234,5"
    assert tankers(41) == "4 beczkowozy po 10 m³"
    assert tankers(52) == "5 beczkowozów po 10 m³"
    assert tankers(9) == "1 beczkowóz po 10 m³"
    assert tankers(120) == "12 beczkowozów po 10 m³"
    assert rain_on(520) == "tyle, ile spada na 5,2 ha przy deszczu 10 mm"
    assert sector8(247.5) == 6 and sector8(350) == 0


def test_example_fixture_matches_contract() -> None:
    from pathlib import Path

    fixture = Path(__file__).parents[1] / "kowr_api" / "demo_data" / "report_example.json"
    report = ParcelReport.model_validate_json(fixture.read_bytes())
    assert report.parcel.id == "260305_5.0022.271/2"
    assert report.layers and report.actions


def test_terrain_archive_note_discloses_earlier_method_year_and_vertical_error() -> None:
    raw = raw_report()
    source = next(row for row in raw["sources"] if row["id"].startswith("nmt"))
    source.update(
        data_date="2023",
        source="Zdj. lotnicze",
        resolution="1.00 m",
        vertical_error_m="0.50",
        url="https://example.org/terrain-2023.asc",
        archive_fallback={"reason": "corrupt_native_archive", "rejected_year": 2024},
    )

    report = build_report(raw, 1.0)
    terrain = next(entry for entry in report.sources if entry.id == source["id"])
    assert terrain.data_date == "2023"
    assert terrain.url.endswith("terrain-2023.asc")
    assert "zdj. lotnicze, 1.00 m" in terrain.name
    assert "błąd wysokości wg GUGiK 0,50 m" in terrain.name
    assert any(
        "2024 r. miał uszkodzony plik" in limit and "2023 r." in limit
        for limit in report.limitations
    )


def test_missing_neighbour_parcel_suppresses_unattributed_pond_recommendation() -> None:
    raw = raw_report()
    raw["ponds"][0].update(on_parcel=None, on_parcel_number=None)
    raw["neighbour_cadastre_incomplete"] = True

    report = build_report(raw, 1.0)
    assert report.water.status == "available"
    assert any(layer.id == "flow" for layer in report.layers)
    assert "P1" not in {action.id for action in report.actions}
    assert "Z1" in {action.id for action in report.actions}
    assert any("numer działki jest nieustalony" in limit for limit in report.limitations)
