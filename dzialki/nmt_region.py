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
    archives_only: bool = False, verify_window: bool = False, max_archives: int | None = None,
    one_metre_only: bool = False,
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
        (
            sheet for group in groups for sheet in group
            if terrain._compatible_sheet(sheet)
            and (not one_metre_only or terrain._sheet_rank(sheet)[0] == 1.0)
        ),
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
        if max_archives is not None:
            urls = {
                candidate["url_do_pobrania"] for sheet in plan for candidate in (
                    sheet, *sheet.get("archive_alternates", []),
                    *sheet.get("coverage_alternates", []),
                )
            }
            if len(urls) > max_archives:
                raise ValueError("Native grid cell exceeds its candidate archive budget")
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
    parser.add_argument(
        "--fixed-grid", action="store_true",
        help="Prepare verified COGs in fixed 1 km cells with a 300 m overlap",
    )
    parser.add_argument("--plan-grid", action="store_true", help="Print fixed cell IDs without source requests")
    parser.add_argument("--scratch-dir", type=Path)
    parser.add_argument("--grid-offset", type=int, default=0)
    parser.add_argument("--max-grid-cells", type=int, default=4)
    parser.add_argument(
        "--reuse-archives", type=Path,
        help="Reuse and fill this existing native source archive directory during fixed-grid preparation",
    )
    args = parser.parse_args()
    if args.fixed_grid or args.plan_grid:
        from . import nmt_grid

        if args.archives_only or args.verify_window:
            parser.error("Fixed cells always verify and publish complete COGs")
        if args.grid_offset < 0 or not 1 <= args.max_grid_cells <= 64:
            parser.error("Use a nonnegative grid offset and 1–64 cells per run")
        options = args.grid_offset, args.max_grid_cells
        if args.plan_grid:
            for number, tile in nmt_grid.plan(tuple(args.bounds), *options):
                print(json.dumps({"offset": number, "cell": tile.name, "bounds": tile.bounds}))
            return
        output = nmt_grid.prepare_cells(
            tuple(args.bounds), args.output_dir, *options,
            scratch=args.scratch_dir, archive_cache=args.reuse_archives,
        )
        print(json.dumps(output))
        if output["failed"]:
            raise SystemExit(1)
        return
    manifest = prepare_region(
        tuple(args.bounds), args.output_dir,
        archives_only=args.archives_only, verify_window=args.verify_window,
    )
    print(json.dumps({"bounds": manifest["bounds"], "archive_sheets": len(manifest["sheets"]),
                      "prepared_utc": manifest["prepared_utc"]}))


if __name__ == "__main__":
    main()
