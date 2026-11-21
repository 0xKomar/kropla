"""Prepare a local regional cache of Copernicus European SWI observations."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import requests

from dzialki.swi_region import CLMS_ATTRIBUTION, CLMS_POLICY, SCHEMA_VERSION, grid_index
from dzialki.swi_source import SourceError, fetch_cells

SCHEMA = """
CREATE TABLE IF NOT EXISTS cells (
    col INTEGER NOT NULL,
    row INTEGER NOT NULL,
    PRIMARY KEY (col, row)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS observations (
    col INTEGER NOT NULL,
    row INTEGER NOT NULL,
    day TEXT NOT NULL,
    collection TEXT NOT NULL,
    version TEXT NOT NULL,
    source_url TEXT NOT NULL,
    etag TEXT NOT NULL,
    swi010 REAL,
    swi020 REAL,
    qflag010 REAL,
    qflag020 REAL,
    ssf INTEGER,
    PRIMARY KEY (col, row, day)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS observations_by_day ON observations(day);
CREATE TABLE IF NOT EXISTS batches (
    sha256 TEXT PRIMARY KEY,
    day TEXT NOT NULL,
    source_url TEXT NOT NULL,
    etag TEXT NOT NULL,
    cell_count INTEGER NOT NULL,
    network_bytes INTEGER NOT NULL,
    source_bytes INTEGER NOT NULL
) WITHOUT ROWID;
"""


def _bbox(value):
    try:
        west, south, east, north = map(float, value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("bbox requires west,south,east,north in EPSG:4326") from error
    northwest, southeast = grid_index(west, north), grid_index(east, south)
    if northwest is None or southeast is None or not (west < east and south < north):
        raise argparse.ArgumentTypeError("bbox must lie on the European grid with west < east and south < north")
    return {
        (col, row) for col in range(northwest[0], southeast[0] + 1)
        for row in range(northwest[1], southeast[1] + 1)
    }


def _asset(value):
    day, separator, url = value.partition("=")
    if not separator or not url.startswith("https://"):
        raise argparse.ArgumentTypeError("asset requires YYYY-MM-DD=https://host/original-file.nc")
    try:
        return date.fromisoformat(day), url
    except ValueError as error:
        raise argparse.ArgumentTypeError("invalid asset date") from error


def initialize(store):
    version = store.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, SCHEMA_VERSION):
        raise ValueError(f"Unsupported SWI cache schema {version}")
    if version == 0 and store.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
        raise ValueError("Existing database is not a regional SWI cache")
    store.executescript(f"BEGIN;{SCHEMA}PRAGMA user_version = {SCHEMA_VERSION};COMMIT;")


def persist(store, batch, expected_cells):
    """Commit one complete daily batch and its provenance together."""
    day = batch["day"]
    rows = batch["observations"]
    if len(rows) != len(expected_cells) or {(row[0], row[1]) for row in rows} != expected_cells:
        raise ValueError("Daily extract does not match the requested cells")
    source = tuple(batch[key] for key in ("collection", "version", "source_url", "etag"))
    if not all(source):
        raise ValueError("Daily extract is missing source metadata")
    payload = json.dumps([day, source, sorted(rows)], separators=(",", ":"), allow_nan=False)
    checksum = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    # Lock before checking the immutable revision so simultaneous runs cannot mix
    # two different source files for the same date.
    store.execute("BEGIN IMMEDIATE")
    with store:
        previous = store.execute(
            "SELECT collection, version, source_url, etag FROM observations WHERE day = ? LIMIT 1",
            (day,),
        ).fetchone()
        if previous is not None and previous != source:
            raise ValueError(f"Different SWI source revision already stored for {day}")
        store.executemany(
            "INSERT OR IGNORE INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(col, row, day, *source, *values) for col, row, *values in rows],
        )
        store.execute(
            "INSERT OR IGNORE INTO batches VALUES (?, ?, ?, ?, ?, ?, ?)",
            (checksum, day, source[2], source[3], len(rows), batch["network_bytes"], batch["source_bytes"]),
        )
    return checksum


def prepare(path, dates, cells, assets, workers):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as store:
        initialize(store)
        with store:
            store.executemany("INSERT OR IGNORE INTO cells VALUES (?, ?)", sorted(cells))
        pending = {}
        for day in dates:
            existing = set(store.execute("SELECT col, row FROM observations WHERE day = ?", (day.isoformat(),)))
            if missing := cells - existing:
                pending[day] = missing
        print(f"{len(cells)} cells, {len(pending)} dates to fetch, {len(dates) - len(pending)} cached")
        if not pending:
            return 0
        failures = 0
        with ProcessPoolExecutor(max_workers=workers) as pool:
            jobs = {
                pool.submit(fetch_cells, day, missing, assets.get(day)): (day, missing)
                for day, missing in pending.items()
            }
            for future in as_completed(jobs):
                day, missing = jobs[future]
                try:
                    batch = future.result()
                    checksum = persist(store, batch, missing)
                except (OSError, SourceError, requests.RequestException, KeyError, ValueError) as error:
                    failures += 1
                    print(f"{day}: gap, {error}", file=sys.stderr)
                    continue
                print(
                    f"{day}: {len(missing)} cells, {batch['version']}, {batch['network_bytes']} bytes, "
                    f"{batch['range_requests']} ranges, selection sha256 {checksum}"
                )
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--bbox", required=True, action="append", type=_bbox)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--asset", action="append", type=_asset, default=[])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.start > args.end or args.workers < 1:
        parser.error("Require start <= end and at least one worker")
    days = [args.start + timedelta(days=offset) for offset in range((args.end - args.start).days + 1)]
    started = time.perf_counter()
    failures = prepare(args.cache, days, set.union(*args.bbox), dict(args.asset), args.workers)
    print(f"{CLMS_ATTRIBUTION}. {CLMS_POLICY}")
    print(f"Regional cache: {args.cache}, {args.cache.stat().st_size} bytes, {time.perf_counter() - started:.3f}s")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
