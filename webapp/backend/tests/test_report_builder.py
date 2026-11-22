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


ECONOMICS: dict[str, Any] = {
    "status": "available",
    "crop": "wheat",
    "price_zl_dt": 82.6,
    "price_range_zl_dt": [66.4, 98.8],
    "price_years": "2023-2025",
    "typical_yield_dt_ha": 55.0,
    "ky": 0.85,
    "ky_range": [0.64, 0.85, 1.05],
    "direct_costs_zl_ha": 4417,
    "area_payments_zl_ha": 665,
    "budget_source": "WODR Poznań",
    "seasons": [
        {"year": 2023, "yield_dt_ha": 60.1, "margin_zl_ha": 1200, "loss_pct": 4.0},
        {"year": 2024, "yield_dt_ha": 41.0, "margin_zl_ha": -400, "loss_pct": 27.0},
    ],
    "margin_zl_ha_mean": 400,
    "margin_zl_ha_worst": -400,
    "worst_year": 2024,
    "yield_dt_ha_mean": 50.5,
    "loss_years": 1,
    "n_years": 2,
    "causes": {
        "dry_years": [2024],
        "deficit_mm": 60.0,
        "weather_mm": 30.0,
        "soil_mm": 25.0,
        "crop_mm": 5.0,
    },
    "measures": [
        {
            "id": "irrigation",
            "title": "Deszczownia",
            "gain_zl_ha_year": -900,
            "gain_low_zl_ha_year": -1500,
            "gain_high_zl_ha_year": -100,
            "years_positive": 0,
            "n_years": 2,
            "capex_zl_ha": 16000,
            "water_m3_ha_year": 1200,
            "verdict": "loses",
        },
        {
            "id": "organic_matter",
            "title": "Międzyplon i obornik",
            "gain_zl_ha_year": 90,
            "gain_low_zl_ha_year": 60,
            "gain_high_zl_ha_year": 120,
            "years_positive": 2,
            "n_years": 2,
            "capex_zl_ha": 0,
            "verdict": "pays",
        },
    ],
    "crop_options": [
        {
            "crop": "winter_rye",
            "margin_zl_ha_mean": 600,
            "margin_zl_ha_worst": 100,
            "current": False,
        },
        {
            "crop": "winter_wheat",
            "margin_zl_ha_mean": 400,
            "margin_zl_ha_worst": -400,
            "current": True,
        },
    ],
}


def test_economics_block_ranks_options_and_cites_gus() -> None:
    report = build_report(raw_report(economics=ECONOMICS), 1.0)
    e = report.economics
    assert e is not None and e.status == "available"
    assert [m.id for m in e.measures] == ["organic_matter", "irrigation"]
    assert e.measures[1].verdict == "loses"
    assert [c.factor for c in e.causes] == ["weather", "soil", "crop"]
    assert sum(c.mm for c in e.causes) == e.dry_deficit_mm
    assert e.crop_options[0].label == "Żyto ozime"
    assert e.why is not None and "gus_bdl" in e.why.source_ids
    assert any(s.id == "gus_bdl" for s in report.sources)


def test_economics_missing_or_unpriced_is_explicit() -> None:
    assert build_report(raw_report(), 1.0).economics is None
    unpriced = build_report(
        raw_report(economics={"status": "unavailable", "reason": "crop_without_market"}), 1.0
    ).economics
    assert unpriced is not None and unpriced.status == "unavailable"
    assert unpriced.reason and "GUS" in unpriced.reason


def test_water_now_and_ditch_weir_follow_water_law() -> None:
    report = build_report(raw_report(), 1.0)
    now = report.water.current
    assert now is not None and 0 <= now.soil_water_pct <= 100
    assert 0 < now.stress_threshold_pct < 100
    weir = next(a for a in report.actions if a.id == "Z1")
    assert any("art. 395 pkt 11" in p for p in weir.permits)
    assert not any("Zgłoszenie wodnoprawne" in p for p in weir.permits)


def test_missing_state_today_keeps_the_ten_season_advice() -> None:
    raw = raw_report()
    raw["water"]["current"] = None
    raw["water"]["data_until"] = "2026-10-31"
    report = build_report(raw, 1.0)
    assert report.water.assessment_unavailable_reason is None
    assert report.water.current is None
    assert report.actions
    assert not any(f.id == "now" for f in report.findings)
    assert any("kończą się 31 października 2026" in item for item in report.limitations)


def test_weir_backwater_on_neighbour_land_needs_written_consent() -> None:
    raw = raw_report()
    weir = raw["weirs"][0]
    weir["watercourse"] = "rów melioracyjny"
    weir["backwater"] = {
        "length_m": 120,
        "own_m": 70,
        "neighbours": [{"id": "260305_5.0022.194/1", "number": "194/1", "length_m": 50}],
        "unattributed_m": 0,
        "line": [[20.38, 50.29], [20.381, 50.291]],
    }
    report = build_report(raw, 1.0)
    action = next(a for a in report.actions if a.id == weir["id"])
    assert action.backwater is not None
    assert action.backwater.procedure == "consent"
    assert action.backwater.neighbours[0].number == "194/1"
    assert "194/1" in action.permits[0] and "art. 395 pkt 11" in action.permits[0]
    owner = [p for p in report.partners if p.parcel_id == "260305_5.0022.194/1"]
    assert owner and weir["id"] in owner[0].action_ids

    weir["backwater"]["neighbours"] = []
    weir["backwater"]["own_m"] = 120
    alone = build_report(raw, 1.0)
    own = next(a for a in alone.actions if a.id == weir["id"])
    assert own.backwater is not None and own.backwater.procedure == "none"
    assert "bez pozwolenia" in own.permits[0]
