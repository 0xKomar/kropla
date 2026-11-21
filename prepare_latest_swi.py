"""Prepare the newest available CLMS European SWI observation across Poland for a server image."""
from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import h5py
import numpy as np
import requests

from dzialki import swi_region, swi_source, swi_static
from prepare_swi_static import _pack_value


def pack_original(original, stage, day, url, etag):
    west, north = swi_region.grid_index(13.9, 55.05)
    east, south = swi_region.grid_index(24.25, 48.95)
    width, height = east - west + 1, south - north + 1
    collection, version = swi_source._asset_parts(day, url)
    raw = np.empty((height, width, swi_static.STRIDE), dtype=np.uint8)
    with h5py.File(original, "r") as source:
        if swi_source._observation_date(source["time"]) != day:
            raise ValueError("NetCDF observation date differs from requested date")
        for axis, start, stop, size, centres in (
            ("lon", west, east, swi_region.WIDTH, [swi_region.grid_cell(i, 0)["longitude"] for i in range(west, east + 1)]),
            ("lat", north, south, swi_region.HEIGHT, [swi_region.grid_cell(0, i)["latitude"] for i in range(north, south + 1)]),
        ):
            coords = source[axis]
            if coords.shape != (size,) or not np.allclose(coords[start:stop + 1], centres, atol=1e-6, rtol=0):
                raise ValueError(f"Unexpected {axis} grid")
        for band, name in enumerate(swi_source.VARIABLES):
            dataset = source[name]
            if dataset.shape != (1, swi_region.HEIGHT, swi_region.WIDTH) or dataset.dtype != np.uint8:
                raise ValueError(f"Unsupported CLMS dataset {name}")
            codes = range(256)
            decoded = swi_source._decode_values(name, dataset, dict(zip(codes, codes)))
            lut = np.array([_pack_value(decoded[i], categorical=name == "SSF") for i in codes], dtype=np.uint8)
            raw[:, :, band] = lut[dataset[0, north:south + 1, west:east + 1]]
    packed = gzip.compress(raw.tobytes(), compresslevel=6, mtime=0)
    if len(packed) > swi_static.MAX_PACK_BYTES:
        raise ValueError("SWI window exceeds reader size budget")
    alias = f"window-{day}.bin.gz"
    observed = day.isoformat()
    metadata = dict(day=observed, collection=collection, version=version, source_url=url, etag=etag)
    window = dict(file=alias, bytes=len(packed), sha256=hashlib.sha256(packed).hexdigest(), days=[metadata])
    manifest = dict(format=swi_static.FORMAT, grid=[west, north, width, height], windows={observed: window})
    (stage / alias).write_bytes(packed)
    (stage / "manifest.json").write_text(json.dumps(manifest) + "\n")


def prepare(destination, budget):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC).date()
    deadline = monotonic() + budget
    with TemporaryDirectory(dir=destination.parent) as name:
        temporary = Path(name)
        original = temporary / "source.nc"
        stage = temporary / "published"
        stage.mkdir()
        for age in range(swi_region.MAX_AGE_DAYS + 1):
            day = today - timedelta(days=age)
            if monotonic() >= deadline:
                break
            try:
                url = swi_source.catalogue_asset(day)
                with requests.get(url, headers={"Accept-Encoding": "identity"}, stream=True,
                                  allow_redirects=False, timeout=(3, 5)) as response:
                    if response.status_code != 200:
                        raise ValueError(f"Source returned HTTP {response.status_code}")
                    etag = response.headers.get("ETag")
                    size = int(response.headers.get("Content-Length", 0))
                    limit = 128 * 1024**2
                    if not etag or etag.startswith("W/") or not 0 <= size <= limit:
                        raise ValueError("Invalid source headers")
                    with original.open("wb") as out:
                        for block in response.iter_content(256 * 1024):
                            if monotonic() >= deadline or out.tell() + len(block) > limit:
                                raise ValueError("Download exceeded budget")
                            out.write(block)
                    if size and original.stat().st_size != size:
                        raise ValueError("Truncated source")
                pack_original(original, stage, day, url, etag)
            except (requests.RequestException, swi_source.SourceError, OSError, KeyError, ValueError) as error:
                print(f"SWI {day}: {error}", flush=True)
                continue
            stage.rename(destination)
            print(f"SWI {day} prepared in {budget - (deadline - monotonic()):.1f} s", flush=True)
            return
    print("No recent SWI snapshot available. The report will mark SWI unavailable.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--timeout", type=int, default=90, help="download budget in seconds")
    args = parser.parse_args()
    prepare(args.destination, args.timeout)
