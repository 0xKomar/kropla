"""Deterministic, resumable preparation of buffered native NMT publication cells."""

from __future__ import annotations

import json
import math
import os
import shutil
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from . import nmt_cog, nmt_region, sources

SIZE = 1000
HALO = 300
MAX_ARCHIVES = 12
MIN_FREE_BYTES = 1024**3


@dataclass(frozen=True)
class Cell:
    x: int
    y: int

    @property
    def name(self):
        return f"grid-{self.x}-{self.y}"

    @property
    def bounds(self):
        return (
            self.x * SIZE - HALO,
            self.y * SIZE - HALO,
            (self.x + 1) * SIZE + HALO,
            (self.y + 1) * SIZE + HALO,
        )


def cells(bounds):
    west, south, east, north = bounds
    if not all(map(math.isfinite, bounds)) or west >= east or south >= north:
        raise ValueError("Supply ordered EPSG:2180 grid bounds")
    for y in range(math.floor(south / SIZE), math.ceil(north / SIZE)):
        for x in range(math.floor(west / SIZE), math.ceil(east / SIZE)):
            yield Cell(x, y)


def plan(bounds, offset, count):
    return islice(enumerate(cells(bounds)), offset, offset + count)


def _check_finished(path, cell):
    index = json.loads((path / "index.json").read_text())
    if index["encoding"] != nmt_cog.ENCODING or tuple(index["bounds"]) != cell.bounds:
        raise ValueError(f"Inconsistent immutable grid edition: {cell.name}")
    if not index["sheets"]:
        raise ValueError(f"No sources in the immutable cell: {cell.name}")
    for sheet in index["sheets"]:
        raster = path / nmt_cog._object_name(sheet)
        if raster.stat().st_size != sheet["cog_bytes"] or nmt_cog._digest(raster) != sheet["cog_sha256"]:
            raise ValueError(f"Native grid source failed verification: {cell.name}/{raster.name}")


def _prepare_cell(cell, output, scratch, archive_cache):
    if shutil.disk_usage(scratch).free < MIN_FREE_BYTES:
        raise OSError("Insufficient space for a native grid cell above the scratch watermark")
    with (
        TemporaryDirectory(prefix="nmt-cell-", dir=scratch) as scratch_name,
        TemporaryDirectory(prefix=".nmt-cell-", dir=output) as release_name,
    ):
        work = Path(scratch_name)
        raw = archive_cache if archive_cache is not None else work / "archives"
        http = work / "http"
        http.mkdir()
        previous = sources.CACHE
        try:
            sources.CACHE = http
            index = nmt_region.prepare_region(
                cell.bounds, raw, archives_only=True, verify_window=True,
                max_archives=MAX_ARCHIVES, one_metre_only=True,
            )
        finally:
            sources.CACHE = previous
        pending = Path(release_name) / "region"
        pending.mkdir()
        objects = output / ".objects"
        for sheet in index["sheets"]:
            name = nmt_cog._object_name(sheet)
            cached = objects / name
            if cached.is_file():
                os.link(cached, pending / name)
        nmt_cog.export_region(
            raw, pending, manifest=index, integer_centimetres=True, min_free_bytes=MIN_FREE_BYTES,
        )
        for raster in pending.glob("*.tif"):
            # Canonical objects save local space across neighboring cells.
            # A subsequent export revalidates the hard-linked raster against the source.
            try:
                os.link(raster, objects / raster.name)
            except FileExistsError:
                pass
        _check_finished(pending, cell)
        pending.rename(output / cell.name)


def prepare_cells(bounds, output, offset, count, *, scratch=None, archive_cache=None):
    """Prepare at most count unfinished cells; retain only complete immutable outputs."""
    if (output / "catalog.json").exists():
        raise ValueError("Prepare changed cells under a new edition directory")
    output.mkdir(parents=True, exist_ok=True)
    (output / ".objects").mkdir(exist_ok=True)
    scratch = scratch if scratch is not None else output
    scratch.mkdir(parents=True, exist_ok=True)
    if archive_cache is not None:
        archive_cache.mkdir(parents=True, exist_ok=True)
    result = {"prepared": [], "already_verified": [], "failed": [], "next_offset": None}
    attempted = 0
    for ordinal, cell in islice(enumerate(cells(bounds)), offset, None):
        if attempted >= count:
            result["next_offset"] = ordinal
            break
        dest = output / cell.name
        if dest.exists():
            _check_finished(dest, cell)
            result["already_verified"].append(cell.name)
            continue
        attempted += 1
        try:
            _prepare_cell(cell, output, scratch, archive_cache)
        except (OSError, ValueError, RuntimeError) as error:
            result["failed"].append({"cell": cell.name, "reason": str(error)})
            continue
        result["prepared"].append(cell.name)
    return result
