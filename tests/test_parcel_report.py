import json
import tempfile
import time
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box, mapping

import parcel_report


class TerrainProgressTests(TestCase):
    def test_available_terrain_is_written_before_weather_finishes(self):
        self._assert_terrain_progress("native")

    def test_overview_preserves_water_and_suppresses_micrositing(self):
        self._assert_terrain_progress("overview")

    def _assert_terrain_progress(self, mode):
        geom = box(700800, 587200, 700810, 587210)
        info = {
            "id": "200702_2.0006.118", "geom": geom, "number": "118",
            "precinct": "Czaplice", "commune": "Czyżew", "county": "wysokomazowiecki",
            "voivodeship": "podlaskie",
        }
        stats = {
            "parcel_id": info["id"], "elev_min_max_m": [121.0, 125.0], "mean_slope_deg": 1.5,
            "inflow_from_upslope_ha": 0.0, "total_area_leaving_parcel_ha": 0.0,
            "closed_depressions_in_parcel": {}, "storm_runoff_mm_CN78": {"35mm": 4.6},
            "search_radius_m": 150, "inflow_points": [{"x": 700805, "y": 587205, "contributing_area_ha": 0.6}],
            "pond_candidates": [],
            "weir_candidates": [], "bdot10k": {"excluded_share_of_search_zone": 0.0},
            "timing_s": {},
        }
        terrain = {
            "stats": stats, "geom": geom, "view": geom, "search": geom.buffer(150),
            "grid": {
                "x0": 700805, "ytop": 587205, "cell": 1,
                "rec": np.full((2, 2), -1), "pmask": np.full((2, 2), True),
                "area_m2": np.ones((2, 2)), "wc": np.full((2, 2), False),
            },
            "neighbours": {}, "feats": [], "flow": [], "depressions": None, "basins": [],
            "exclusion": None, "windbreak": None, "shelter": None, "dem_meta": {},
        }
        zones = {key: {"geom": None, "share_pct": 0.0}
                 for key in ("erosion", "waterlogging", "drying")}
        natura = {"checked": True, "in_site": True,
                  "sites": [{"code": "PLB260001", "name": "Dolina Nidy", "kind": "OSO"}],
                  "source": parcel_report.natura2000.SOURCE, "error": None}

        with tempfile.TemporaryDirectory() as directory:
            progress = Path(directory) / "terrain.json"
            selection = Path(directory) / "parcel.json"
            selection.write_text(json.dumps({
                **{key: value for key, value in info.items() if key != "geom"},
                "polygons": [mapping(parcel_report.webmap._wgs(geom))["coordinates"]],
                "source_url": parcel_report.sources.uldk_transport.EGIB_WFS_URL,
            }), encoding="utf-8")

            def weather(*args):
                deadline = time.monotonic() + 2
                while not progress.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                if not progress.exists():
                    raise AssertionError("terrain phase must be published before the water phase")
                return {"status": "available", "seasons": [{"year": 2024}]}

            with (
                patch("parcel_report.parcel_info", side_effect=AssertionError("duplicate ULDK lookup")),
                patch("parcel_report.soil_info", return_value={"awc_mm": 120.0}),
                patch("parcel_report.imgw.wind_rose", return_value=(None, None, [], [])),
                patch("parcel_report.bdot.prepare"),
                patch("parcel_report.natura2000.check", return_value=natura),
                patch("parcel_terrain.analyze", return_value=terrain) as analyze,
                patch("parcel_terrain.sources.parcel_at", side_effect=ValueError("bad ULDK record")),
                patch("parcel_report.risk.zones", return_value=zones),
                patch("parcel_report.waterhistory.history", side_effect=weather),
            ):
                status, final = parcel_report.run(
                    info["id"], date(2024, 6, 15), "maize", 150, 300, progress, selection, mode,
                )
            partial = json.loads(progress.read_text())

        self.assertEqual(status, 0)
        self.assertTrue(analyze.call_args.kwargs["geom"].equals_exact(geom, 1e-6))
        self.assertEqual(final["parcel"]["commune"], info["commune"])
        self.assertEqual(final["sources"][0]["url"], parcel_report.sources.uldk_transport.EGIB_WFS_URL)
        self.assertEqual(partial["analysis_date"], "2024-06-15")
        self.assertEqual(partial["terrain"]["storm_runoff_mm_CN78"], {"35mm": 4.6})
        self.assertEqual(partial["water"], {"status": "unavailable", "reason": "processing", "seasons": []})
        self.assertEqual(partial["layers"]["parcel"], final["layers"]["parcel"])
        self.assertEqual(final["water"]["status"], "available")
        self.assertIsNone(final["windbreak"])
        self.assertEqual(final["natura2000"], natura)
        self.assertIn("natura2000", {value["id"] for value in final["sources"]})
        if mode == "native":
            self.assertTrue(partial["neighbour_cadastre_incomplete"])
            self.assertTrue(final["neighbour_cadastre_incomplete"])
            self.assertNotIn("from_parcel", final["inflow_points"][0])
        else:
            self.assertEqual(analyze.call_args.kwargs["terrain_mode"], "overview")
            self.assertEqual(final["terrain_mode"], "overview")
            self.assertEqual(final["risk"], {})
            self.assertEqual(final["inflow_points"], [])
            self.assertTrue({"flow", "ponds", "weirs", "depressions", "inflow_points",
                             "risk_erosion", "windbreak"}.isdisjoint(final["layers"]))
            source = next(value for value in final["sources"] if value["id"] == "nmt_wcs_5m")
            self.assertEqual(source["resolution"], "5 m")
            self.assertFalse(source["data_date"])

    def test_selected_geometry_preserves_multipart_boundaries_and_holes(self):
        first = box(21, 52, 21.01, 52.01)
        hole = box(21.002, 52.002, 21.008, 52.008)
        second = box(21.02, 52, 21.03, 52.01)
        shape = MultiPolygon([Polygon(first.exterior, [hole.exterior]), second])
        parcel_id = "200702_2.0006.118"

        with tempfile.TemporaryDirectory() as directory:
            selection = Path(directory) / "parcel.json"
            selection.write_text(json.dumps({
                "id": parcel_id, "polygons": mapping(shape)["coordinates"],
            }), encoding="utf-8")
            result = parcel_report.selected_parcel_info(parcel_id, selection)
            with self.assertRaisesRegex(ValueError, "Selected parcel ID"):
                parcel_report.selected_parcel_info("other", selection)

        recovered = parcel_report.webmap._wgs(result["geom"])
        self.assertTrue(recovered.equals_exact(shape, 1e-10))
        self.assertGreater(result["geom"].area, 1000)
