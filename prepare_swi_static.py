"""Publish a versioned, lossless SWI static directory from a prepared SQLite cache."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from dzialki import swi_region, swi_static


def _pack_value(value, categorical=False):
    if value is None:
        return swi_static.MISSING
    encoded = value if categorical else value * 2
    if not 0 <= encoded <= (4 if categorical else 200) or encoded != int(encoded):
        raise ValueError("Prepared SWI value cannot be represented losslessly")
    return int(encoded)


def publish(cache, destination):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    uri = cache.resolve().as_uri() + "?mode=ro"
    budget = swi_static.MAX_RAW_BYTES // (swi_static.STRIDE * (swi_region.MAX_AGE_DAYS + 1))
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != swi_region.SCHEMA_VERSION:
            raise ValueError("Unsupported SWI cache schema")
        west, north, east, south = db.execute("SELECT min(col), min(row), max(col), max(row) FROM cells").fetchone()
        if west is None:
            raise ValueError("The SWI cache does not register any cells")
        width, height = east - west + 1, south - north + 1
        if width * height > budget:
            raise ValueError("The SWI region needs a smaller published extent")
        unset = bytes([swi_static.MISSING]) * swi_static.STRIDE
        background = bytearray(bytes([swi_static.UNREGISTERED]) * width * height * swi_static.STRIDE)

        def offset(col, row):
            return ((row - north) * width + col - west) * swi_static.STRIDE

        for col, row in db.execute("SELECT col, row FROM cells"):
            start = offset(col, row)
            background[start : start + swi_static.STRIDE] = unset

        provenance = db.execute(
            "SELECT DISTINCT day, collection, version, source_url, etag FROM observations ORDER BY day"
        ).fetchall()
        if not provenance or len({row[0] for row in provenance}) != len(provenance):
            raise ValueError("The SWI cache lacks data or contains mixed source revisions")

        manifest = {"format": swi_static.FORMAT, "grid": [west, north, width, height], "windows": {}}
        recent = []
        with TemporaryDirectory(prefix=".swi-", dir=destination.parent) as name:
            temporary = Path(name)
            stage = temporary / destination.name
            stage.mkdir()
            for day, collection, version, source_url, etag in provenance:
                raw = background.copy()
                for col, row, a, b, qa, qb, state in db.execute(
                    "SELECT col, row, swi010, swi020, qflag010, qflag020, ssf FROM observations WHERE day = ?",
                    (day,),
                ):
                    start = offset(col, row)
                    raw[start : start + swi_static.STRIDE] = bytes(
                        [*(_pack_value(value) for value in (a, b, qa, qb)), _pack_value(state, categorical=True)]
                    )
                meta = dict(day=day, collection=collection, version=version, source_url=source_url, etag=etag)
                cutoff = date.fromisoformat(day) - timedelta(days=swi_region.MAX_AGE_DAYS)
                recent = [(row, data) for row, data in recent if date.fromisoformat(row["day"]) >= cutoff]
                recent.append((meta, raw))
                alias = f"window-{day}.bin.gz"
                packed = gzip.compress(b"".join(data for _, data in recent), compresslevel=6, mtime=0)
                if len(packed) > swi_static.MAX_PACK_BYTES:
                    raise ValueError("The SWI window exceeded its compressed size budget")
                (stage / alias).write_bytes(packed)
                manifest["windows"][day] = dict(file=alias, bytes=len(packed), sha256=hashlib.sha256(packed).hexdigest(),
                                                  days=[row for row, _ in recent])
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            stage.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    publish(args.cache, args.destination)
