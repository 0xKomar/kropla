"""Prepare an official ULDK parcel index, independently from the API workers.

Acquire by exact IDs (one per line) or import a saved JSONL ULDK snapshot.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import tempfile
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from . import parcel_index, parcel_wfs, uldk


def _bounds(source_row: str) -> tuple[str, tuple[float, float, float, float]]:
    fields = source_row.split("|")
    if len(fields) != 7 or not fields[-1].startswith("SRID=4326;"):
        raise ValueError("Expected the standard seven-column EPSG:4326 ULDK response")
    parcel = uldk._parse_row(source_row)
    if not uldk.TERYT_RE.fullmatch(parcel.id):
        raise ValueError(f"Invalid official parcel ID: {parcel.id}")
    points = []
    for polygon in parcel.polygons:
        for ring in polygon:
            if len(ring) < 4:
                raise ValueError(f"Incomplete parcel ring: {parcel.id}")
            points.extend(ring)
    if not points or not all(
        math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90
        for lon, lat in points
    ):
        raise ValueError(f"Invalid WGS84 coordinates: {parcel.id}")
    x, y = zip(*points)
    if parcel.area_ha <= 0:
        raise ValueError(f"Parcel area is not positive: {parcel.id}")
    return parcel.id, (min(x), max(x), min(y), max(y))


def build(
    sources: Iterable[str], destination: Path, *, source_url: str = uldk.ULDK_URL
) -> dict[str, object]:
    """Publish only a complete verified index, replacing an existing DB atomically."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as f:
        staging = Path(f.name)
    try:
        db = sqlite3.connect(staging)
        try:
            db.executescript(
                """CREATE TABLE parcels (id TEXT NOT NULL UNIQUE, source_row TEXT NOT NULL);
                CREATE VIRTUAL TABLE parcel_bounds USING rtree(
                    rowid, min_lon, max_lon, min_lat, max_lat
                );
                CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);"""
            )
            count = 0
            digest = hashlib.sha256()
            for row in sources:
                parcel_id, bounds = _bounds(row)
                stored = db.execute(
                    "INSERT INTO parcels (id, source_row) VALUES (?, ?)", (parcel_id, row)
                )
                db.execute(
                    "INSERT INTO parcel_bounds VALUES (?, ?, ?, ?, ?)", (stored.lastrowid, *bounds)
                )
                digest.update(row.encode())
                digest.update(b"\n")
                count += 1
            if count == 0:
                raise ValueError("The source snapshot contains no parcels")
            manifest: dict[str, object] = {
                "rows": count,
                "prepared_utc": datetime.now(UTC).isoformat(),
                "source": source_url,
                "crs": "EPSG:4326",
                "source_rows_sha256": digest.hexdigest(),
                "complete_coverage": False,
            }
            db.executemany(
                "INSERT INTO metadata VALUES (?, ?)",
                ((key, json.dumps(value)) for key, value in manifest.items()),
            )
            db.execute(f"PRAGMA user_version = {parcel_index.SCHEMA_VERSION}")
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check did not pass")
        finally:
            db.close()
        os.replace(staging, destination)
        return manifest
    finally:
        staging.unlink(missing_ok=True)


def _fetch_rows(ids: Iterable[str]) -> list[str]:
    rows = []
    for parcel_id in ids:
        if not uldk.TERYT_RE.fullmatch(parcel_id):
            raise ValueError(f"Expected exact parcel ID: {parcel_id}")
        matches = uldk._rows(
            uldk._fetch(
                {
                    "request": "GetParcelById",
                    "id": parcel_id,
                    "result": uldk.RESULT,
                    "srid": "4326",
                }
            )
        )
        if len(matches) != 1 or matches[0].split("|", 1)[0] != parcel_id:
            raise ValueError(f"ULDK did not return an exact, unique match: {parcel_id}")
        rows.append(matches[0])
        time.sleep(0.2)
    return rows


def _snapshot_rows(path: Path) -> list[str]:
    rows = []
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if not isinstance(row, str):
            raise ValueError("Expected a JSON string containing the official ULDK row")
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ids", type=Path, help="Text file of exact ULDK parcel IDs")
    group.add_argument("--snapshot", type=Path, help="JSONL copy of official parcel rows")
    group.add_argument("--wfs-regions", type=Path, help="JSON file of bounded EPSG:2180 regions")
    parser.add_argument("--save-snapshot", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshot-source", choices=("uldk", "wfs"), default="uldk")
    args = parser.parse_args()
    source_url = uldk.ULDK_URL
    try:
        if args.ids:
            ids = dict.fromkeys(
                line.strip() for line in args.ids.read_text().splitlines() if line.strip()
            )
            rows = _fetch_rows(ids)
        elif args.wfs_regions:
            rows = parcel_wfs.fetch(parcel_wfs.read_regions(args.wfs_regions))
            source_url = parcel_wfs.URL
        else:
            rows = _snapshot_rows(args.snapshot)
            if args.snapshot_source == "wfs":
                source_url = parcel_wfs.URL
        manifest = build(rows, args.output, source_url=source_url)
        if args.save_snapshot:
            args.save_snapshot.write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
            )
        print(json.dumps(manifest))
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, uldk.UldkError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
