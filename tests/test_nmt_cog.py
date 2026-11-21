import hashlib
import json
import re
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import numpy as np
import pytest
from shapely.geometry import box

from dzialki import nmt_cog, terrain


@contextmanager
def range_server(directory):
    requests = []

    class RangedFiles(BaseHTTPRequestHandler):
        def _path(self):
            candidate = directory / urlsplit(self.path).path.lstrip("/")
            if not candidate.resolve().is_relative_to(directory.resolve()):
                return directory
            return candidate

        def do_HEAD(self):
            path = self._path()
            if not path.is_file() or path.suffix != ".tif":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()

        def do_GET(self):
            path = self._path()
            if not path.is_file():
                self.send_error(404)
                return
            if path.suffix == ".json":
                data = path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                requests.append(
                    (str(path.relative_to(directory)), len(data), len(data))
                )
                return
            if path.suffix != ".tif":
                self.send_error(404)
                return
            length = path.stat().st_size
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
            if not match:
                self.send_error(400, "Use a single byte range")
                return
            start, end = map(int, match.groups())
            end = min(end, length - 1)
            if start > end:
                self.send_error(416)
                return
            count = end - start + 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
            self.send_header("Content-Length", str(count))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            with path.open("rb") as file:
                file.seek(start)
                self.wfile.write(file.read(count))
            requests.append((path.name, count, length))

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), RangedFiles) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            worker.join()


def prepared_region(directory):
    directory.mkdir()
    shapes = []
    rng = np.random.default_rng(31)
    for name, west in (("left", 0), ("right", 1200)):
        url = f"https://example.test/{name}.asc"
        alias = hashlib.sha256(url.encode()).hexdigest()[:16]
        stem = directory / f"{name}_2025_{alias}"
        # Realistic Float32 blocks large enough for range access to read a subset of each tile.
        grid = rng.uniform(30, 150, size=(1000, 1200)).astype(np.float32)
        np.save(stem.with_suffix(".npy"), grid)
        stem.with_suffix(".hdr.json").write_text(
            json.dumps(
                {
                    "nrows": 1000,
                    "ncols": 1200,
                    "xllcorner": west,
                    "yllcorner": 0,
                    "cellsize": 1,
                    "source_url": url,
                }
            )
        )
        shapes.append(
            {
                "godlo": name,
                "year": 2025,
                "url_do_pobrania": url,
                "char_przestrz": "1 m",
                "uklad_xy": "PL-1992",
                "uklad_h": "PL-EVRF2007-NH",
                "zrodlo_danych": "Skaning laserowy",
                "geometry": box(west, 0, west + 1200, 1000).__geo_interface__,
            }
        )
    (directory / "index.json").write_text(
        json.dumps(
            {
                "version": 1,
                "bounds": [0, 0, 2400, 1000],
                "sheets": shapes,
            }
        )
    )
    return shapes


def test_real_cog_ranges_preserve_seam_and_archive_fallback(tmp_path, monkeypatch):
    prepared = tmp_path / "archive"
    output = tmp_path / "cog"
    shapes = prepared_region(prepared)
    index = nmt_cog.export_region(prepared, output)
    # Half-cell bounds exercise the existing rounding convention on both sides of the seam.
    area = (1120.5, 565, 1270.5, 693.5)
    expected = terrain._assemble_dem(area, shapes, raw=prepared, local_only=True)
    with range_server(output) as (base, ranges):
        optional = {
            "KOWR_NMT_COG_MANIFEST": str(index),
            "KOWR_NMT_COG_BASE_URL": base,
            "KOWR_NMT_REGION": str(prepared),
        }
        for key, value in optional.items():
            monkeypatch.setenv(key, value)
        actual = terrain.load_dem(area, buffer=0)
        for tile, _, length in ranges:
            assert sum(count for name, count, _ in ranges if name == tile) < length
        assert len({tile for tile, _, _ in ranges}) == 2
        assert expected[1:] == actual[1:]
        np.testing.assert_array_equal(expected[0], actual[0])

    # A fresh origin avoids GDAL's process-level range cache masking the missing file.
    next(iter(output.glob("*.tif"))).unlink()
    with range_server(output) as (base, _):
        assert nmt_cog.load_window((0, 0, 2500, 800), index, base) is None
        monkeypatch.setenv("KOWR_NMT_COG_BASE_URL", base)
        with pytest.raises(nmt_cog.CogSourceError):
            nmt_cog.load_window(area, index, base)
        fallback = terrain.load_dem(area, buffer=0)
        assert expected[1:] == fallback[1:]
        np.testing.assert_array_equal(expected[0], fallback[0])
