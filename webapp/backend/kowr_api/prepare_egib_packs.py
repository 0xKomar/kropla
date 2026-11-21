"""Export bounded static geometry tiles and exact ID references from an EGiB SQLite index."""

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from contextlib import closing
from itertools import groupby
from pathlib import Path
from typing import Any

from . import parcel_index
from . import parcel_static as packs

QUERY = """
SELECT p.rowid, p.id, p.source_row, b.min_lon, b.min_lat, b.max_lon, b.max_lat
FROM parcel_bounds AS b CROSS JOIN parcels AS p ON p.rowid = b.rowid
WHERE b.min_lon <= ? AND b.max_lon >= ? AND b.min_lat <= ? AND b.max_lat >= ?
ORDER BY p.rowid
"""


def cells(bounds: Sequence[float]) -> set[tuple[int, int]]:
    west, south, east, north = bounds
    if not (14 <= west < east <= 25 and 48 < south < north < 56):
        raise ValueError("Expected west, south, east, north in Poland (EPSG:4326)")
    start_x, start_y = packs.cell(west, south)
    end_x, end_y = (
        max(x, math.ceil(bound * packs.GRID_SCALE) - 1)
        for x, bound in zip((start_x, start_y), (east, north), strict=True)
    )
    return {(x, y) for x in range(start_x, end_x + 1) for y in range(start_y, end_y + 1)}


def encode(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def describe(blob: bytes) -> packs.Descriptor:
    return {"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}


def generate(
    index: Path,
    output: Path,
    edition: str,
    tiles: set[tuple[int, int]] | None,
    *,
    max_bytes: int = 128 * 1024**2,
    reserve: int = 0,
) -> dict[str, Any]:
    if not re.fullmatch("[A-Za-z0-9_-]{1,80}", edition):
        raise ValueError("Choose a unique named edition")
    if (
        (tiles is not None and not 0 < len(tiles) <= 5_000)
        or not 0 < max_bytes <= 24 * 1024**3
        or reserve < 0
    ):
        raise ValueError("Choose up to 5,000 manual cells and a positive bounded byte budget")
    if output.exists():
        raise ValueError("A published edition is immutable")
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < reserve + max_bytes:
        raise ValueError("Insufficient disk space for the edition and protected reserve")

    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".egib-packs-") as temporary:
        stage = Path(temporary) / "egib"
        stage.mkdir()
        groups: dict[str, dict[str, packs.Descriptor]] = defaultdict(dict)
        used = 0

        def write(path: str, blob: bytes) -> packs.Descriptor:
            nonlocal used
            used += len(blob)
            if used > max_bytes or shutil.disk_usage(stage).free < reserve + len(blob):
                raise ValueError("EGiB export reached its disk budget")
            file = stage / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(blob)
            return describe(blob)

        def write_pack(group: str, key: str, rows: Sequence[Sequence[object]]) -> None:
            raw = encode({"edition": edition, "group": group, "key": key, "rows": rows})
            if len(raw) > packs.MAX_EXPANDED:
                raise ValueError(f"EGiB pack too large: {group}/{key}")
            blob = gzip.compress(raw, compresslevel=5, mtime=0)
            if len(blob) > packs.MAX_PACK:
                raise ValueError(f"EGiB pack too large: {group}/{key}")
            groups[group][key] = write(f"groups/{group}/{key}.json.gz", blob)

        uri = f"{index.resolve().as_uri()}?mode=ro&immutable=1"
        with (
            closing(sqlite3.connect(uri, uri=True)) as db,
            closing(sqlite3.connect(Path(temporary) / "pointers.sqlite3")) as pointers,
        ):
            if db.execute("PRAGMA user_version").fetchone() != (parcel_index.SCHEMA_VERSION,):
                raise ValueError("Unexpected EGiB index schema")
            meta = {
                key: json.loads(value)
                for key, value in db.execute("SELECT key,value FROM metadata")
            }
            if not meta["source"].startswith("https://"):
                raise ValueError("EGiB index requires authoritative source metadata")
            if tiles is None:
                tiles = set()
                for west, south, east, north in db.execute(
                    "SELECT min_lon, min_lat, max_lon, max_lat FROM parcel_bounds"
                ):
                    # R*Tree bounds are outward rounded. Include touching cells too.
                    start_x, start_y = packs.cell(west, south)
                    end_x, end_y = packs.cell(east, north)
                    tiles.update(
                        (x, y) for x in range(start_x, end_x + 1) for y in range(start_y, end_y + 1)
                    )
                if not tiles:
                    raise ValueError("EGiB source is empty")
            pointers.executescript(
                "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
                "CREATE TABLE pointers "
                "(id TEXT PRIMARY KEY, x INTEGER, y INTEGER, rowid_ref INTEGER)"
                " WITHOUT ROWID;"
            )
            for x, y in sorted(tiles):
                size = packs.GRID_SCALE
                bounds = (
                    math.nextafter((x + 1) / size, math.inf),
                    math.nextafter(x / size, -math.inf),
                    math.nextafter((y + 1) / size, math.inf),
                    math.nextafter(y / size, -math.inf),
                )
                rows = []
                refs = []
                for row_id, id_, blob, west, south, east, north in db.execute(QUERY, bounds):
                    payload = parcel_index._source_row(blob)
                    rows.append([row_id, [west, south, east, north], payload])
                    refs.append((id_, x, y, row_id))
                pointers.executemany("INSERT OR IGNORE INTO pointers VALUES (?, ?, ?, ?)", refs)
                pointers.commit()
                write_pack(packs.tile_group(x, y), packs.tile_key(x, y), rows)
            id_count = pointers.execute("SELECT count(*) FROM pointers").fetchone()[0]
            stream = pointers.execute("SELECT id, x, y, rowid_ref FROM pointers ORDER BY id")
            for full_key, group_rows in groupby(stream, lambda record: packs.id_key(record[0])):
                if full_key is None:
                    raise ValueError("Unexpected cadastral identifier in EGiB index")
                rows = []
                for id_, x, y, row_id in group_rows:
                    variants = db.execute(
                        "SELECT DISTINCT source_row FROM parcels WHERE id=? LIMIT 2", (id_,)
                    ).fetchall()
                    # A partial region still checks ID variants against the entire input DB.
                    rows.append([id_, x, y, row_id] if len(variants) == 1 else [id_])
                write_pack(*full_key, rows)
        catalog: dict[str, Any] = {
            "schema": packs.SCHEMA,
            "edition": edition,
            "crs": "EPSG:4326",
            "grid_scale": packs.GRID_SCALE,
            "source": meta["source"],
            "source_modified": meta.get("source_modified"),
            "source_sha256": meta.get("source_sha256"),
            "groups": {},
            "cell_count": len(tiles),
            "id_count": id_count,
            "complete_coverage": False,
        }
        for group, members in sorted(groups.items()):
            shard = encode({"edition": edition, "group": group, "packs": members})
            if len(shard) > packs.MAX_MANIFEST:
                raise ValueError(f"EGiB group manifest too large: {group}")
            catalog["groups"][group] = write(f"groups/{group}/manifest.json", shard)
        root = encode(catalog)
        if len(root) > packs.MAX_MANIFEST:
            raise ValueError("EGiB edition manifest too large")
        write("manifest.json", root)
        os.rename(stage, output)
    return {"bytes": used, **catalog}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--edition", required=True)
    bounds = parser.add_mutually_exclusive_group(required=True)
    bounds.add_argument(
        "--all", action="store_true", help="Every spatial cell represented by the input index"
    )
    bounds.add_argument(
        "--bbox",
        nargs=4,
        type=float,
        action="append",
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
    )
    parser.add_argument("--max-bytes", type=int, default=128 * 1024**2)
    parser.add_argument("--min-free-gib", type=int, default=35)
    args = parser.parse_args()
    try:
        tiles = None if args.all else set().union(*(cells(bounds) for bounds in args.bbox))
        print(
            json.dumps(
                generate(
                    args.index,
                    args.output,
                    args.edition,
                    tiles,
                    max_bytes=args.max_bytes,
                    reserve=args.min_free_gib * 1024**3,
                ),
                indent=2,
            )
        )
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
