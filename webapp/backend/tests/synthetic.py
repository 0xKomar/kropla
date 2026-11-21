"""Minimal synthetic raw analysis output (shape of `parcel_report.py` JSON), no network."""

import copy
from typing import Any

SQUARE = [[20.0, 50.0], [20.0014, 50.0], [20.0014, 50.0009], [20.0, 50.0009], [20.0, 50.0]]


def _fc(features: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": features}


def _pt(lon: float, lat: float, **props: Any) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": props,
    }


def _poly(props: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [SQUARE]},
        "properties": props or {},
    }


def _season(year: int, rating: str, deficit: float, partial: bool = False) -> dict[str, Any]:
    return {
        "year": year,
        "partial": partial,
        "start": f"{year}-03-01",
        "end": f"{year}-07-20",
        "rain_mm": 250.0,
        "et0_mm": 400.0,
        "balance_mm": -150.0,
        "etc_mm": 380.0,
        "eta_mm": 380.0 - deficit,
        "crop_deficit_mm": deficit,
        "deficit_share": deficit / 380.0,
        "stress_days": int(deficit / 2),
        "rating": rating,
    }


BASE: dict[str, Any] = {
    "version": 1,
    "generated_at": "2026-06-15T10:00:00+00:00",
    "analysis_date": "2026-06-15",
    "crop": "winter_wheat",
    "parcel": {
        "id": "260305_5.0022.271/2",
        "number": "271/2",
        "precinct": "Zakrzów",
        "commune": "Skalbmierz",
        "county": "kazimierski",
        "voivodeship": "świętokrzyskie",
        "area_ha": 0.99,
        "geometry": {"type": "Polygon", "coordinates": [SQUARE]},
        "centroid": [20.0007, 50.00045],
    },
    "terrain": {
        "elev_min_max_m": [241.9, 254.2],
        "mean_slope_deg": 5.0,
        "inflow_from_upslope_ha": 22.0,
        "total_area_leaving_parcel_ha": 23.0,
        "closed_depressions_in_parcel": {"cells_m2": 98, "volume_m3": 5.0, "max_depth_m": 0.14},
        "storm_runoff_mm_CN78": {"20mm": 0.4, "35mm": 4.6, "50mm": 11.9},
        "search_radius_m": 150.0,
    },
    "inflow_split_ha": {"watercourse": 15.0, "surface": 7.0},
    "scs_cn": 78,
    "inflow_points": [{"x": 1.0, "y": 2.0, "contributing_area_ha": 0.6, "lonlat": [20.001, 50.0]}],
    "ponds": [
        {
            "id": "P1",
            "contributing_area_ha": 4.5,
            "storm_runoff_m3": {"20mm": 19.0, "35mm": 210.0, "50mm": 538.0},
            "local_slope_deg": 4.2,
            "basin": [
                {"dam_h_m": 1.0, "area_m2": 730, "volume_m3": 326.0},
                {"dam_h_m": 1.5, "area_m2": 1307, "volume_m3": 830.0},
                {"dam_h_m": 2.0, "area_m2": 2144, "volume_m3": 1688.0},
            ],
            "in_parcel": False,
            "on_parcel": "260305_5.0022.220/2",
            "on_parcel_number": "220/2",
            "distance_to_parcel_m": 67.0,
            "near": ["las"],
            "drains_into_parcel": True,
            "parcel_share_draining_here_pct": 0.0,
            "lonlat": [20.002, 50.001],
        }
    ],
    "weirs": [
        {
            "id": "Z1",
            "contributing_area_ha": 19.5,
            "bed_slope_pct": 0.3,
            "backwater_m": 200,
            "storage_m3": 90,
            "watercourse": "rów melioracyjny",
            "name": None,
            "in_parcel": False,
            "distance_to_parcel_m": 40.0,
            "lonlat": [20.003, 50.0],
        }
    ],
    "weir_height_m": 0.6,
    "windbreak": {
        "line": [[20.0, 50.0], [20.0, 50.001]],
        "length_m": 145,
        "tree_height_m": 10.0,
        "shelter_reach_m": 150.0,
        "shelter_share_of_parcel_pct": 100.0,
    },
    "wind": {
        "prevailing_from_deg": 247.5,
        "mean_speed_ms": 2.8,
        "stations": ["Kraków-Balice", "Tarnów"],
        "years": [2023, 2024, 2025],
    },
    "risk": {
        "erosion": {
            "area_ha": 0.33,
            "share_pct": 33.2,
            "gully_length_m": 99,
            "steep_share_pct": 29.6,
            "max_area_on_gully_ha": 0.85,
        },
        "waterlogging": {
            "area_ha": 0.006,
            "share_pct": 0.6,
            "depression_share_pct": 0.4,
            "thresholds": {"twi_value": 5.3},
        },
        "drying": {"area_ha": 0.01, "share_pct": 1.0, "thresholds": {"twi_value": 3.2}},
        "slope_parcel_deg": {"mean": 5.0},
    },
    "neighbours": [
        {
            "id": "260305_5.0022.220/2",
            "number": "220/2",
            "role": "pond",
            "geometry": {"type": "Polygon", "coordinates": [SQUARE]},
        }
    ],
    "bdot_objects": [
        {
            "kind": "road",
            "manager": "gminna",
            "road_number": "378011T",
            "distance_m": 2.4,
            "flow_crossings": 7,
        },
        {"kind": "forest", "distance_m": 1.2, "flow_crossings": 0},
        {"kind": "ditch", "distance_m": 40.0, "flow_crossings": 2},
    ],
    "soil": {
        "complex": "1",
        "complex_name": "pszenny bardzo dobry",
        "soil_type": "Cd",
        "awc_mm": 190.0,
        "awc_source": "soil_map_complex",
        "awc_class": "high",
    },
    "water": {
        "status": "available",
        "crop": "winter_wheat",
        "season_stages": ["03-01", "04-10", "05-15", "06-25", "07-20"],
        "kc": [0.7, 1.15, 0.3],
        "root_depth_m": 1.0,
        "taw_mm": 190,
        "stations": [
            {"name": "Kraków-Balice", "distance_km": 49.2, "years": [2017, 2026]},
            {"name": "Tarnów", "distance_km": 51.6, "years": [2017, 2026]},
        ],
        "data_until": "2026-06-15",
        "seasons": [
            _season(2017, "wet", 27.0),
            _season(2018, "very_dry", 103.0),
            _season(2019, "normal", 37.0),
            _season(2020, "normal", 11.0),
            _season(2021, "wet", 8.0),
            _season(2022, "very_dry", 75.0),
            _season(2023, "wet", 12.0),
            _season(2024, "dry", 48.0),
            _season(2025, "dry", 74.0),
            _season(2026, "dry", 50.0, partial=True),
        ],
        "current": {
            "date": "2026-06-15",
            "in_season": True,
            "soil_water_pct": 42.0,
            "rain_30d_mm": 30.0,
            "et0_30d_mm": 110.0,
            "balance_30d_mm": -80.0,
            "balance_30d_normal_mm": -40.0,
            "data_lag_days": 0,
        },
    },
    "layers": {
        "parcel": _fc([_poly({"id": "260305_5.0022.271/2"})]),
        "flow": _fc(
            [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[20.0, 50.0], [20.001, 50.001]],
                    },
                    "properties": {"cls": 1, "ha": 2.5},
                }
            ]
        ),
        "ponds": _fc([_pt(20.002, 50.001, id="P1"), _pt(20.004, 50.001, id="P9")]),
        "weirs": _fc([_pt(20.003, 50.0, id="Z1")]),
        "risk_erosion": _fc([_poly({"share_pct": 33.2})]),
        "risk_drying": _fc([]),
        "roads": _fc(
            [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "GeometryCollection",
                        "geometries": [
                            {"type": "LineString", "coordinates": [[20.0, 50.0], [20.001, 50.0]]},
                            {"type": "Point", "coordinates": [20.0, 50.0]},
                        ],
                    },
                    "properties": {"manager": "gminna", "attrs": {"nested": 1}},
                }
            ]
        ),
    },
    "sources": [
        {
            "id": "uldk",
            "name": "ULDK",
            "provider": "GUGiK",
            "url": "https://uldk.gugik.gov.pl/",
            "data_date": "2026-06-15",
            "used_for": "parcel geometry",
        },
        {
            "id": "nmt_M-34-65-B-b-1-3",
            "name": "NMT",
            "provider": "GUGiK",
            "url": "https://example.org/nmt.asc",
            "data_date": "2023",
            "used_for": "terrain",
        },
        {
            "id": "bdot10k",
            "name": "BDOT10k",
            "provider": "GUGiK",
            "url": "https://example.org/bdot.zip",
            "data_date": "2025-09-04",
            "used_for": "roads, ditches, forest, buildings",
        },
        {
            "id": "imgw_daily",
            "name": "IMGW",
            "provider": "IMGW-PIB",
            "url": "https://danepubliczne.imgw.pl/",
            "data_date": "2016-01-01 – 2026-06-15",
            "used_for": "water history",
        },
    ],
}


def raw_report(**overrides: Any) -> dict[str, Any]:
    raw = copy.deepcopy(BASE)
    raw.update(overrides)
    return raw
