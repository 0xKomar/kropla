import json
import tempfile
import time
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box, mapping
from shapely.ops import unary_union

import parcel_report
import parcel_terrain


class WaterCoverageTests(TestCase):
    def test_rejects_a_lake_but_keeps_fields_with_ponds_or_ditches(self):
        parcel = box(0, 0, 100, 100)
        water = {"kind": "water", "geom": box(0, 0, 35, 100)}
        parcel_terrain.check_land_cover(parcel, [water, water, {"kind": "ditch", "geom": parcel}])
        with self.assertRaisesRegex(parcel_terrain.PredominantlyNonAgricultural, "95%"):
            parcel_terrain.check_land_cover(parcel, [water, {"kind": "water", "geom": box(35, 0, 95, 100)}])


    def test_estate_and_mixed_nonfarm_cover(self):
        parcel = box(0, 0, 100, 100)
        estate = {"kind": "builtup", "geom": box(0, 0, 60, 100)}
        with self.assertRaisesRegex(parcel_terrain.PredominantlyNonAgricultural, "60%.*zabudowa"):
            parcel_terrain.check_land_cover(parcel, [estate])
        building = {"kind": "building", "geom": box(0, 0, 20, 100)}
        woods = {"kind": "forest", "geom": box(20, 0, 50, 100)}
        parcel_terrain.check_land_cover(parcel, [building, building, woods])
        lake = {"kind": "water", "geom": box(50, 0, 65, 100)}
        with self.assertRaisesRegex(parcel_terrain.PredominantlyNonAgricultural, "65%"):
            parcel_terrain.check_land_cover(parcel, [building, woods, lake])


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

            def weather(*args, **kwargs):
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


def test_slow_soil_probe_preserves_valid_contours_and_does_not_retry(tmp_path, monkeypatch):
    from collections import Counter
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.parse import parse_qs, urlsplit

    from shapely.geometry import box

    attempted = []

    class SoilProvider(BaseHTTPRequestHandler):
        def do_GET(self):
            bbox = parse_qs(urlsplit(self.path).query)["BBOX"][0]
            attempted.append(bbox)
            if bbox == "40.0,40.0,60.0,60.0":
                time.sleep(6)
                return
            body = b'<FeatureInfo><FIELDS KOMPLEKS="2" TYPPODTYP="A"/></FeatureInfo>'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    monkeypatch.setattr(parcel_report.sources, "CACHE", tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), SoilProvider) as server:
        monkeypatch.setattr(parcel_report.sources, "SOIL_WMS", f"http://127.0.0.1:{server.server_port}/")
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            started = time.monotonic()
            soil = parcel_report.soil_info(box(0, 0, 100, 100), 20.0, 52.0)
            assert time.monotonic() - started < 6.0
        finally:
            server.shutdown()
            worker.join()
    assert len(attempted) == 5
    assert set(Counter(attempted).values()) == {1}
    assert soil["hits"] == 4
    assert soil["awc_source"] == "soil_map_complex"
    assert soil["complex"] == "2"


def test_pond_drainage_keeps_the_original_step_limit_and_rounding():
    rec = (np.arange(4002) - 1).reshape(1, -1)
    mask = np.zeros_like(rec, dtype=bool)
    mask[0, [4000, 4001]] = True
    pond = {"x": 0, "y": 0}
    parcel_report.pond_relations({
        "rec": rec, "pmask": mask, "x0": 0, "ytop": 0, "cell": 1,
    }, [pond])
    assert pond["parcel_share_draining_here_pct"] == 50.0
    assert not pond["drains_into_parcel"]

    rec = np.full((1, 2001), -1, dtype=int)
    rec[0, 1:8] = 0
    mask = np.ones_like(rec, dtype=bool)
    mask[0, 0] = False
    parcel_report.pond_relations({
        "rec": rec, "pmask": mask, "x0": 0, "ytop": 0, "cell": 1,
    }, [pond])
    assert pond["parcel_share_draining_here_pct"] == round(100 * (7 / 2000), 1)


class CombinedAreaTests(TestCase):
    @staticmethod
    def member(parcel_id, geometry):
        return {
            "id": parcel_id, "number": parcel_id.rsplit(".", 1)[-1],
            "precinct": "Test", "commune": "Test", "county": "Test",
            "voivodeship": "Test", "polygons": [mapping(geometry)["coordinates"]],
        }

    def test_overlapping_parcels_are_unioned_without_double_counting(self):
        first = box(20.0, 50.0, 20.001, 50.001)
        second = box(20.0005, 50.0, 20.0015, 50.001)
        members = [self.member("260305_5.0022.1", first), self.member("260305_5.0022.2", second)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "combined.json"
            path.write_text(json.dumps({**members[0], "members": members}), encoding="utf-8")
            selected = parcel_report.selected_parcel_info(members[0]["id"], path)
        recovered = parcel_report.webmap._wgs(selected["geom"])
        expected = unary_union([first, second])
        self.assertLess(recovered.symmetric_difference(expected).area, expected.area * 1e-5)
        self.assertLess(recovered.area, first.area + second.area)
        self.assertEqual(selected["parcel_ids"], [member["id"] for member in members])

    def test_distant_parcels_are_rejected_before_terrain_loading(self):
        members = [
            self.member("260305_5.0022.1", box(20.0, 50.0, 20.001, 50.001)),
            self.member("260305_5.0022.2", box(21.0, 51.0, 21.001, 51.001)),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "combined.json"
            path.write_text(json.dumps({**members[0], "members": members}), encoding="utf-8")
            with self.assertRaisesRegex(parcel_report.CombinedAreaError, "zbyt duży"):
                parcel_report.selected_parcel_info(members[0]["id"], path)

    def test_terrain_mask_excludes_polygon_holes(self):
        shape = Polygon(box(0, 0, 4, 4).exterior, [box(1, 1, 3, 3).exterior])
        mask, _, _ = parcel_terrain.raster_mask(shape, 0, 4, 1, (4, 4))
        self.assertEqual(int(mask.sum()), 12)
        self.assertFalse(mask[1:3, 1:3].any())

    def test_combined_selection_is_analyzed_as_one_area(self):
        first = box(700800, 587200, 700810, 587210)
        second = box(700810, 587200, 700820, 587210)
        geom = unary_union([first, second])
        members = [
            self.member("200702_2.0006.118", parcel_report.webmap._wgs(first)),
            self.member("200702_2.0006.119", parcel_report.webmap._wgs(second)),
        ]
        stats = {
            "parcel_id": members[0]["id"], "elev_min_max_m": [121.0, 125.0],
            "mean_slope_deg": 1.5, "inflow_from_upslope_ha": 0.0,
            "total_area_leaving_parcel_ha": 0.0, "closed_depressions_in_parcel": {},
            "storm_runoff_mm_CN78": {"35mm": 4.6}, "search_radius_m": 150,
            "inflow_points": [], "pond_candidates": [], "weir_candidates": [],
            "bdot10k": {"excluded_share_of_search_zone": 0.0}, "timing_s": {},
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
        with tempfile.TemporaryDirectory() as directory:
            selection = Path(directory) / "parcels.json"
            selection.write_text(json.dumps({**members[0], "members": members}), encoding="utf-8")
            with (
                patch("parcel_report.parcel_info", side_effect=AssertionError("duplicate lookup")),
                patch("parcel_report.soil_info", return_value={"awc_mm": 120.0}),
                patch("parcel_report.imgw.wind_rose", return_value=(None, None, [], [])),
                patch("parcel_report.bdot.prepare"),
                patch("parcel_report.natura2000.check", return_value={"status": "unavailable"}),
                patch("parcel_terrain.analyze", return_value=terrain) as analyze,
                patch("parcel_report.risk.zones", return_value=zones),
                patch("parcel_report.waterhistory.history", return_value={"status": "unavailable", "seasons": []}),
                patch("dzialki.swi_region.latest", return_value=None),
            ):
                status, result = parcel_report.run(
                    members[0]["id"], date(2024, 6, 15), "maize", 150, 300,
                    selected_parcel=selection,
                )
        self.assertEqual(status, 0)
        self.assertEqual(analyze.call_count, 1)
        self.assertAlmostEqual(analyze.call_args.kwargs["geom"].area, geom.area, places=3)
        self.assertEqual(analyze.call_args.kwargs["county_prefixes"], ["2007"])
        self.assertEqual(result["parcel"]["parcel_ids"], [member["id"] for member in members])
        self.assertAlmostEqual(result["parcel"]["area_ha"], 0.02, places=4)
