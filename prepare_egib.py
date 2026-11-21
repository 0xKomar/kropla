"""Build an atomic cadastral index from GUGiK's official EPSG:2180 GeoParquet export."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import zlib
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import shapely
from pyarrow import parquet
from pyproj import Transformer

SOURCE = "https://opendata.geoportal.gov.pl/InneDane/latest_exports/eziudp_wfs/PARQUET/0_dzialki.parquet"
ID_PATTERN = re.compile(r"^\d{6}_\d\.\d{4}\.\S+$")
COLUMNS = ("id_dzialki", "numer_dzialki", "nazwa_obrebu", "nazwa_gminy", "geometry")
BATCH_SIZE = 32_768
SCHEMA_VERSION = 1
TO_WGS84 = Transformer.from_crs(2180, 4326, always_xy=True)

SCHEMA = """
CREATE TABLE parcels (id TEXT NOT NULL, source_row BLOB NOT NULL);
CREATE VIRTUAL TABLE parcel_bounds USING rtree(
    rowid, min_lon, max_lon, min_lat, max_lat
);
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def _text(value: object) -> str:
    return value.strip().replace("|", " ") if isinstance(value, str) else ""


def _parquet(path: Path) -> parquet.ParquetFile:
    source = parquet.ParquetFile(path)
    geo = json.loads((source.metadata.metadata or {}).get(b"geo", b"{}"))
    primary = geo.get("primary_column")
    geometry = geo.get("columns", {}).get(primary, {})
    crs = geometry.get("crs") or {}
    if (
        primary != "geometry"
        or geometry.get("encoding") != "WKB"
        or crs.get("id") != {"authority": "EPSG", "code": 2180}
        or not set(COLUMNS).issubset(source.schema_arrow.names)
    ):
        source.close()
        raise ValueError("Expected the official EPSG:2180 EGiB GeoParquet schema")
    return source


def _batch_rows(batch):
    raw_geometries = batch.column("geometry").to_pylist()
    shapes = shapely.from_wkb(raw_geometries, on_invalid="ignore")
    good_shapes = np.flatnonzero(
        np.isin(shapely.get_type_id(shapes), (3, 6))
        & ~shapely.is_empty(shapes)
        & shapely.is_valid(shapes)
    )
    projected = shapely.transform(
        shapes[good_shapes], TO_WGS84.transform, interleaved=False
    )
    bounds = shapely.bounds(projected)
    geometries = shapely.to_wkt(projected, rounding_precision=9)
    ids = batch.column("id_dzialki").to_pylist()
    numbers = batch.column("numer_dzialki").to_pylist()
    precincts = batch.column("nazwa_obrebu").to_pylist()
    communes = batch.column("nazwa_gminy").to_pylist()
    for index, wkt, (west, south, east, north) in zip(
        good_shapes, geometries, bounds, strict=True
    ):
        parcel_id = _text(ids[index])
        if not ID_PATTERN.fullmatch(parcel_id) or not (
            14 <= west < east <= 25 and 48 < south < north < 56
        ):
            continue
        number = _text(numbers[index]) or parcel_id.rsplit(".", 1)[-1]
        row = "|".join(
            (parcel_id, "", "", _text(communes[index]), _text(precincts[index]), number,
             "SRID=4326;" + wkt)
        )
        yield parcel_id, zlib.compress(row.encode(), level=1), west, east, south, north


def build(source_path: Path, output: Path, *, source_modified: str | None = None) -> dict:
    """Read every source row, build both indexes, and publish one complete file."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", delete=False) as f:
        staging = Path(f.name)
    try:
        with source_path.open("rb") as f:
            source_sha256 = hashlib.file_digest(f, "sha256").hexdigest()
        with closing(_parquet(source_path)) as source, closing(sqlite3.connect(staging)) as db:
            # The unpublished staging file can be discarded after an interruption.
            db.executescript(
                "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
                "PRAGMA page_size=16384; PRAGMA cache_size=-262144; PRAGMA temp_store=FILE;"
                + SCHEMA
            )
            saved = scanned = 0
            for batch in source.iter_batches(batch_size=BATCH_SIZE, columns=list(COLUMNS)):
                records = list(_batch_rows(batch))
                db.executemany(
                    "INSERT INTO parcels(rowid, id, source_row) VALUES (?, ?, ?)",
                    ((rowid, parcel_id, payload)
                     for rowid, (parcel_id, payload, *_) in enumerate(records, saved + 1)),
                )
                db.executemany(
                    "INSERT INTO parcel_bounds VALUES (?, ?, ?, ?, ?)",
                    ((rowid, west, east, south, north)
                     for rowid, (_, _, west, east, south, north) in enumerate(records, saved + 1)),
                )
                saved += len(records)
                scanned += batch.num_rows
                db.commit()
                if scanned // 1_000_000 != (scanned - batch.num_rows) // 1_000_000:
                    print(f"Scanned {scanned:,}/{source.metadata.num_rows:,}", file=sys.stderr)
            if not saved or scanned != source.metadata.num_rows:
                raise ValueError("EGiB import did not read the entire nonempty snapshot")

            db.execute("CREATE INDEX parcels_id_idx ON parcels(id)")
            duplicates = db.execute(
                "SELECT count(*) FROM (SELECT id FROM parcels GROUP BY id HAVING count(*) > 1)"
            ).fetchone()[0]
            manifest = {
                "source": SOURCE,
                "source_modified": source_modified,
                "source_bytes": source_path.stat().st_size,
                "source_sha256": source_sha256,
                "prepared_utc": datetime.now(UTC).isoformat(),
                "crs": "EPSG:4326",
                "source_crs": "EPSG:2180",
                "source_rows": scanned,
                "rows": saved,
                "invalid_rows_excluded": scanned - saved,
                "ids_with_multiple_records": duplicates,
                "complete_coverage": False,
                "transformation": "Reprojected to WGS84, compressed, indexed by ID and extent.",
            }
            db.executemany(
                "INSERT INTO metadata VALUES (?, ?)",
                ((key, json.dumps(value)) for key, value in manifest.items()),
            )
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check did not pass")
        with staging.open("rb") as f:
            os.fsync(f.fileno())
        os.replace(staging, output)
        return manifest
    finally:
        staging.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet", type=Path, help="Locally downloaded official EGiB export")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-modified", help="Last-Modified timestamp from the provider")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.parquet, args.output, source_modified=args.source_modified)))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
