from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import numpy as np

from dzialki.nmt_window import NmtWindowError, fetch_nmt_window

BOUNDS = (1.0, 1.0, 8.0, 8.0)
HEADER = b"ncols 2\nnrows 2\nxllcorner 0.00001\nyllcorner 0\ncellsize 5\n"
VALID = HEADER + b"120.5 121\n122 123.25\n"


class NmtWindowTests(TestCase):
    @patch("dzialki.nmt_window.subprocess.run")
    def test_fetches_aligned_data_and_reuses_validated_cache(self, run):
        run.return_value = CompletedProcess([], 0, stdout=VALID)
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            cold = fetch_nmt_window(BOUNDS, buffer_m=0, cache_dir=cache)
            warm = fetch_nmt_window(BOUNDS, buffer_m=0, cache_dir=cache)

        run.assert_called_once()
        query = parse_qs(urlsplit(cold.source_url).query)
        self.assertEqual(query["BBOX"], ["0,0,10,10"])
        self.assertEqual(query["CRS"], ["EPSG:2180"])
        self.assertEqual(query["COVERAGE"], ["DTM_PL-EVRF2007-NH"])
        self.assertEqual((cold.west, cold.north, cold.spacing_m), (0, 10, 5))
        self.assertFalse(cold.cache_hit)
        self.assertTrue(warm.cache_hit)
        np.testing.assert_array_equal(
            cold.elevation_m, [[120.5, 121.0], [122.0, 123.25]]
        )
        np.testing.assert_array_equal(cold.elevation_m, warm.elevation_m)

    @patch("dzialki.nmt_window.subprocess.run")
    def test_refuses_bad_responses_without_caching_them(self, run):
        for payload in (
            b'<?xml version="1.0"?><ServiceExceptionReport/>',
            b"\x89PNG\r\n\x1a\n",
            HEADER + b"120 121\n",
            HEADER + b"120 121\n122 -9999\n",
            HEADER + b"NODATA_value -32768\n120 121\n122 -32768\n",
            VALID.replace(b"yllcorner 0", b"yllcorner 42"),
            VALID.replace(b"cellsize 5", b"cellsize 1"),
        ):
            with self.subTest(payload=payload), TemporaryDirectory() as directory:
                run.return_value = CompletedProcess([], 0, stdout=payload)
                cache = Path(directory)
                with self.assertRaises(NmtWindowError):
                    fetch_nmt_window(BOUNDS, buffer_m=0, cache_dir=cache)
                self.assertEqual(list(cache.iterdir()), [])

    @patch("dzialki.nmt_window.subprocess.run", side_effect=TimeoutExpired("curl", 26))
    def test_sets_a_wall_clock_limit_on_provider_download(self, run):
        with self.assertRaisesRegex(NmtWindowError, "timed out"):
            fetch_nmt_window(BOUNDS, buffer_m=0)
        self.assertEqual(run.call_args.kwargs["timeout"], 26)
        self.assertIn("--max-time", run.call_args.args[0])

    @patch("dzialki.nmt_window.subprocess.run")
    def test_limits_requested_grid_size(self, run):
        with self.assertRaisesRegex(ValueError, "one million cells"):
            fetch_nmt_window((0, 0, 10_000, 10_000), buffer_m=0)
        run.assert_not_called()
