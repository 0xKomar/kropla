"""Build a resumable 5 km BDOT edition with official PRG border coverage."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path

from pyproj import Transformer
from shapely import make_valid, transform
from shapely.geometry import box, shape
from shapely.prepared import prep

from dzialki import bdot, bdot_index, bdot_packs
from prepare_bdot_packs import MAX_BATCH_BYTES, generate

PRG_SOURCE = (
    "https://ogcapi.geoportal.gov.pl/res/ims/maps/PRG/apiFeatures/"
    "collections/GranicaPanstwa/items?f=json&limit=5"
)


def nationwide_cells(border):
    prg = json.loads(border)
    [feature] = prg["features"]
    if feature["properties"]["nazwaJednostki"] != "POLSKA":
        raise ValueError(
            "A single official PRG country geometry for Poland is required"
        )
    polygon = shape(feature["geometry"])
    if polygon.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("PRG did not return a polygon")
    national = transform(
        polygon,
        Transformer.from_crs("EPSG:4326", "EPSG:2180", always_xy=True).transform,
        interleaved=False,
    )
    # A full neighboring pass covers report buffers crossing the state border.
    area = make_valid(national).buffer(bdot_packs.GRID_M)
    if not 3e11 < area.area < 4e11:
        raise ValueError("Unexpected projected size of the PRG boundary")
    coverage = prep(area)
    west, south, east, north = area.bounds
    side = bdot_packs.GRID_M
    bounds = tuple(int(value // side) for value in (west, south, east, north))
    result = {}
    for x in range(bounds[0], bounds[2] + 1):
        for y in range(bounds[1], bounds[3] + 1):
            if coverage.intersects(
                box(x * side, y * side, (x + 1) * side, (y + 1) * side)
            ):
                key = bdot_packs.partition_key(bdot_packs.tile_name(x, y))
                result.setdefault(key, []).append((x, y))
    return result, feature["properties"]["idWersja"]


def read_partition(directory, cells, edition, *, recheck):
    file = directory / "manifest.json"
    raw = file.read_bytes()
    manifest = json.loads(raw)
    required = {bdot_packs.tile_name(*xy) for xy in cells}
    if manifest["edition"] != edition or set(manifest["tiles"]) != required:
        raise ValueError(
            f"Partition has a mismatched edition or cell set: {directory.name}"
        )
    sizes = 0
    for key, item in manifest["tiles"].items():
        tile = directory / "tiles" / f"{key}.json.gz"
        sizes += item["bytes"]
        if tile.stat().st_size != item["bytes"] or (
            recheck and hashlib.sha256(tile.read_bytes()).hexdigest() != item["sha256"]
        ):
            raise ValueError(f"Partition checksum failed for {key}")
    if sizes != manifest["bytes"]:
        raise ValueError(f"Partition size mismatch: {directory.name}")
    return {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "tile_bytes": sizes,
        "tile_count": len(required),
    }


def write_json_atomic(path, data):
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(part, path)


def build(index, output, edition, border, jobs, max_bytes, reserve):
    if not 1 <= jobs <= 8 or max_bytes <= 0 or reserve < 0:
        raise ValueError("Invalid jobs or space limits")
    if output.exists():
        raise ValueError("The published output directory already exists")
    if shutil.disk_usage(output.parent).free < reserve:
        raise ValueError("Insufficient disk space to protect the reserve")
    boundary = border.read_bytes()
    work, boundary_version = nationwide_cells(boundary)
    with bdot_index.open_index(index, tuple(bdot.LAYERS)) as db:
        [source] = db.execute(
            "SELECT value FROM metadata WHERE name='snapshot'"
        ).fetchone()
    plan = {
        "edition": edition,
        "snapshot_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "boundary_sha256": hashlib.sha256(boundary).hexdigest(),
        "partitions": len(work),
        "cells": sum(map(len, work.values())),
    }
    stage = output.with_name(f".{output.name}.partial")
    stage.mkdir(exist_ok=True)
    partitions = stage / "partitions"
    partitions.mkdir(exist_ok=True)
    # An OS-level SQLite write lock is released on process exit and survives resumption.
    lock_path = output.with_name(f".{output.name}.lock")
    with closing(sqlite3.connect(lock_path, timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if output.exists():
            raise ValueError("The published output directory already exists")
        marker = stage / "plan.json"
        if marker.exists() and json.loads(marker.read_bytes()) != plan:
            raise ValueError("The existing staged edition used different source data")
        write_json_atomic(marker, plan)
        complete = {
            name: read_partition(path, cells, edition, recheck=True)
            for name, cells in work.items()
            if (path := partitions / name).exists()
        }
        start = time.monotonic()
        prior = len(complete)
        print(json.dumps({**plan, "resumed_partitions": prior}), flush=True)
        used = sum(item["tile_bytes"] + item["bytes"] for item in complete.values())
        if (
            used > max_bytes
            or shutil.disk_usage(stage).free < reserve + max_bytes - used
        ):
            raise ValueError(
                "Insufficient disk space for the remaining build and reserve"
            )
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            tasks = {
                pool.submit(
                    generate,
                    index,
                    partitions / name,
                    edition,
                    cells,
                    MAX_BATCH_BYTES,
                    reserve,
                ): name
                for name, cells in work.items()
                if name not in complete
            }
            for next_task in as_completed(tasks):
                name = tasks[next_task]
                next_task.result()
                entry = read_partition(
                    partitions / name, work[name], edition, recheck=True
                )
                complete[name] = entry
                used += entry["tile_bytes"] + entry["bytes"]
                if used > max_bytes or shutil.disk_usage(stage).free < reserve:
                    for pending in tasks:
                        pending.cancel()
                    raise ValueError(
                        "National BDOT preparation reached its disk budget"
                    )
                elapsed = time.monotonic() - start
                count = len(complete)
                print(
                    json.dumps(
                        {
                            "done": count,
                            "total": len(work),
                            "bytes": used,
                            "seconds": round(elapsed, 2),
                            "est_remaining_seconds": round(
                                elapsed * (len(work) - count) / (count - prior)
                            ),
                        }
                    ),
                    flush=True,
                )
        manifest = {
            "schema": bdot_packs.SCHEMA,
            "edition": edition,
            "grid_m": bdot_packs.GRID_M,
            "crs": "EPSG:2180",
            "source": bdot_packs.SOURCE_URL,
            "classes": list(bdot.LAYERS),
            "coverage": {
                "source": PRG_SOURCE,
                "version": boundary_version,
                "border_buffer_m": bdot_packs.GRID_M,
                "tile_count": plan["cells"],
                "source_snapshot": json.loads(source),
                "source_snapshot_sha256": plan["snapshot_sha256"],
                "boundary_sha256": plan["boundary_sha256"],
            },
            "partitions": dict(sorted(complete.items())),
            "bytes": used,
        }
        write_json_atomic(stage / "manifest.json", manifest)
        os.rename(stage, output)
        return {
            "output": str(output),
            "partitions": len(complete),
            "tiles": plan["cells"],
            "bytes": used,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--edition", required=True)
    parser.add_argument(
        "--border",
        type=Path,
        required=True,
        help=f"Official country polygon from {PRG_SOURCE}",
    )
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--max-bytes", type=int, default=10 * 1024**3)
    parser.add_argument("--reserve-bytes", type=int, default=65 * 1024**3)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                build(
                    args.index,
                    args.output,
                    args.edition,
                    args.border,
                    args.jobs,
                    args.max_bytes,
                    args.reserve_bytes,
                )
            ),
            flush=True,
        )
    except (
        OSError,
        TypeError,
        ValueError,
        sqlite3.Error,
        bdot_index.PreparedBdotUnavailable,
    ) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
