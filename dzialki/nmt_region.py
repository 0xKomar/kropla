"""Prepare a local snapshot of the official GUGiK NMT archive for a region.

Run independently of report requests. Bounds are west, south, east, north
in EPSG:2180 and must include the analysis buffer of any parcel to be served.
"""
from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from shapely.geometry import shape

from . import terrain


def prepare_region(
    bounds: tuple[float, float, float, float], directory: Path, *,
    archives_only: bool = False, verify_window: bool = False,
) -> dict:
    west, south, east, north = bounds
    if not all(map(math.isfinite, bounds)) or west >= east or south >= north:
        raise ValueError("Supply ordered EPSG:2180 region bounds")
    if not archives_only and (directory / "index.json").exists():
        raise ValueError("Prepare a new directory for an updated region")
    with ThreadPoolExecutor(max_workers=4) as workers:
        groups = list(workers.map(lambda year: terrain._index_sheets(bounds, year, regional=True),
                                  terrain.INDEX_YEARS))
    candidates = sorted(
        (sheet for group in groups for sheet in group if terrain._compatible_sheet(sheet)),
        key=terrain._sheet_rank,
    )
    sheets = []
    footprints = {}
    for sheet in candidates:
        footprint = shape(sheet["geometry"])
        same_name = footprints.setdefault(sheet["godlo"], [])
        if any(prior.covers(footprint) for prior in same_name):
            continue
        same_name.append(footprint)
        sheets.append(terrain._archive_choices(sheet, candidates))
    if not sheets:
        raise ValueError("No compatible PL-1992/EVRF2007 NMT archive sheets intersect this region")
    if verify_window:
        if (east - west) * (north - south) > 16_000_000:
            raise ValueError("A verified native publication window must cover at most 16 km²")
        plan = [terrain._coverage_choices(sheet, candidates) for sheet in sheets]
        native, *_, selected = terrain._assemble_native(bounds, plan, raw=directory)
        if not native.size or not np.isfinite(native).all():
            raise terrain.NmtCoverageUnavailable("Native inputs leave gaps in the prepared region")
    else:
        with ThreadPoolExecutor(max_workers=4) as workers:
            selected = [used for used, _, _ in workers.map(
                lambda sheet: terrain._read_archive_choice(sheet, raw=directory), sheets,
            )]
    # Full offline queries only use this manifest once every selected array is ready.
    manifest = {"version": 1, "prepared_utc": datetime.now(UTC).isoformat(),
                "bounds": bounds, "index_source": terrain.NMT_INDEX, "sheets": selected}
    if not archives_only:
        terrain._replace_file(directory / "index.json", lambda fh: fh.write(json.dumps(manifest).encode()))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounds", type=float, nargs=4, metavar="BOUND")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--archives-only", action="store_true",
        help="Fill a shared archive directory without replacing or creating its regional index.",
    )
    parser.add_argument(
        "--verify-window", action="store_true",
        help="Require finite 1 m coverage for the supplied window, recovering gaps from compatible archives.",
    )
    args = parser.parse_args()
    manifest = prepare_region(
        tuple(args.bounds), args.output_dir,
        archives_only=args.archives_only, verify_window=args.verify_window,
    )
    print(json.dumps({"bounds": manifest["bounds"], "archive_sheets": len(manifest["sheets"]),
                      "prepared_utc": manifest["prepared_utc"]}))


if __name__ == "__main__":
    main()
