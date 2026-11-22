import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from shapely.geometry import box

from dzialki import terrain
from dzialki.nmt_region import prepare_region


def sheet(name, year, geometry=None):
    return {"godlo": name, "year": year, "geometry": (geometry or box(0, 0, 4, 4)).__geo_interface__,
            "char_przestrz": "1.00 m", "zrodlo_danych": "Skaning laserowy",
            "uklad_xy": "PL-1992", "uklad_h": "PL-EVRF2007-NH",
            "url_do_pobrania": f"https://example.test/{name}-{year}.asc"}


def ascii_grid(value=10):
    return ("ncols 4\nnrows 4\nxllcorner 0\nyllcorner 0\ncellsize 1\nnodata_value -9999\n"
            + (f"{value} {value} {value} {value}\n" * 4)).encode()


class TestPreparedTerrain(unittest.TestCase):
    def test_archive_index_paginates_and_reads_2180_axis_order(self):
        def page(identifier):
            return f"""<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0"
                xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:gugik="http://www.gugik.gov.pl"
                numberMatched="2" numberReturned="1">
                <wfs:member><gugik:SkorowidzNMT2024 gml:id="{identifier}">
                <gugik:godlo>{identifier}</gugik:godlo>
                <gugik:url_do_pobrania>https://example.test/{identifier}.asc</gugik:url_do_pobrania>
                <gml:Polygon><gml:exterior><gml:LinearRing><gml:posList>10 20 10 24 12 24 12 20 10 20
                </gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
                </gugik:SkorowidzNMT2024></wfs:member></wfs:FeatureCollection>"""

        with patch.object(terrain.sources, "cached_get", side_effect=[page("a"), page("b")]) as get:
            rows = terrain._index_sheets((20, 10, 24, 12), 2024, regional=True)
        self.assertEqual(["a", "b"], [row["godlo"] for row in rows])
        self.assertEqual((20, 10, 24, 12), terrain.shape(rows[0]["geometry"]).bounds)
        self.assertEqual(1, get.call_args.args[1]["STARTINDEX"])

    def test_compares_archive_and_prepared_memory_mapped_windows(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive"
            region = Path(tmp) / "region"
            candidate = sheet("test", 2024)
            with (patch.object(terrain, "RAW", archive),
                  patch.object(terrain, "find_sheets", return_value=[candidate]),
                  patch.object(terrain.sources, "cached_get", return_value=ascii_grid())):
                baseline = terrain.load_dem((0, 0, 4, 4), 0)
            with (patch.object(terrain, "_index_sheets", side_effect=lambda b, y, regional: [candidate] if y==2024 else []),
                  patch.object(terrain.sources, "cached_get", return_value=ascii_grid())):
                prepare_region((0, 0, 4, 4), region)
            with (patch.dict("os.environ", {"KOWR_NMT_REGION": str(region)}),
                  patch.object(terrain.sources, "cached_get", side_effect=AssertionError("no network")),
                  patch.object(terrain, "find_sheets", side_effect=AssertionError("no fresh index"))):
                result = terrain.load_dem((0, 0, 4, 4), 0)
            np.testing.assert_array_equal(baseline[0], result[0])
            self.assertEqual(baseline[1:], result[1:])

    def test_archive_warmup_reuses_single_source_across_rectangles(self):
        candidate = sheet("test", 2024)
        with (
            TemporaryDirectory() as tmp,
            patch.object(
                terrain, "_index_sheets",
                side_effect=lambda bounds, year, regional: [candidate] if year == 2024 else [],
            ),
            patch.object(terrain.sources, "cached_get", return_value=ascii_grid()) as get,
        ):
            archive = Path(tmp)
            for bounds in ((0, 0, 4, 4), (1, 1, 3, 3)):
                manifest = prepare_region(bounds, archive, archives_only=True)
                self.assertEqual(manifest["bounds"], bounds)
            get.assert_called_once()
            self.assertFalse((archive / "index.json").exists())

    def test_falls_back_on_missing_raster_outside_region_and_nodata(self):
        with TemporaryDirectory() as tmp:
            region = Path(tmp)
            candidate = sheet("missing", 2025)
            (region / "index.json").write_text(json.dumps({"version": 1, "bounds": [0,0,4,4], "sheets": [candidate]}))
            with patch.dict("os.environ", {"KOWR_NMT_REGION": tmp}):
                for bounds in ((0,0,4,4),(-2,0,4,4)):
                    with (patch.object(terrain, "find_sheets", return_value=[candidate]) as index,
                                  patch.object(terrain, "RAW", region / "fallback"),
                          patch.object(terrain.sources, "cached_get", return_value=ascii_grid(88))):
                        if bounds[0] < 0:
                            with self.assertRaises(terrain.NmtCoverageUnavailable):
                                terrain.load_dem(bounds, 0)
                        else:
                            grid, *_ = terrain.load_dem(bounds, 0)
                            self.assertEqual(grid[0, -1], 88)
                        index.assert_called_once_with(bounds)
                with patch.object(terrain.sources, "cached_get", return_value=ascii_grid(-9999)):
                    terrain._read_sheet(candidate, raw=region)
                with (patch.object(terrain, "find_sheets", return_value=[candidate]) as index,
                      patch.object(terrain, "RAW", region / "fallback")):
                    grid, *_ = terrain.load_dem((0,0,4,4), 0)
                    index.assert_called_once()
                    self.assertTrue(np.isfinite(grid).all())

    def test_retains_older_uncovered_footprint_and_removes_dominated_duplicate(self):
        with TemporaryDirectory() as tmp:
            new = sheet("same", 2025, box(0,0,2,2))
            old = sheet("same", 2024, box(0,0,4,4))
            covered = sheet("same", 2023, box(0,0,1,1))
            by_year = {2025: new, 2024: old, 2023: covered}
            dest = Path(tmp)
            with (patch.object(terrain, "_index_sheets", side_effect=lambda b, y, regional: [by_year[y]] if y in by_year else []),
                  patch.object(terrain.sources, "cached_get", return_value=ascii_grid())):
                manifest = prepare_region((0,0,4,4), dest)
            self.assertEqual([2025,2024], [row["year"] for row in manifest["sheets"]])
            self.assertEqual([old["year"]], [row["year"] for row in terrain._region_sheets(dest, (3, 3, 4, 4))])

    def test_coarse_archive_pasting_matches_repeat_then_crop(self):
        raw = np.arange(20, dtype=np.float32).reshape(4,5)
        raw[0,1] = np.nan
        coarse = {"cellsize": 5, "xllcorner": 0, "yllcorner": 0, "nrows": 4}
        actual = np.full((8,9), np.nan)
        actual[0,0] = 42
        expected = actual.copy()
        expanded = np.repeat(np.repeat(raw,5,axis=0),5,axis=1)
        np.copyto(expected, expanded[1:9,4:13], where=np.isnan(expected))
        terrain._paste_sheet(actual, coarse, raw, 4, 19, 1)
        np.testing.assert_array_equal(actual, expected)

    def test_archive_paste_preserves_fine_decimation_and_odd_extent(self):
        raw = np.arange(63, dtype=np.float32).reshape(7,9)
        info = {"cellsize": .5, "xllcorner": 0, "yllcorner": 0, "nrows": 7}
        actual = np.full((4,4), np.nan)
        terrain._paste_sheet(actual, info, raw, 1, 3.5, 1)
        np.testing.assert_array_equal(actual, raw[::2, 2::2])


if __name__ == "__main__":
    unittest.main()
