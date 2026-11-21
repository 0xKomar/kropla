"""Read a prepared WGS84 parcel boundary snapshot using SQLite and R*Tree."""

from __future__ import annotations

import json
import math
import os
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .uldk import Parcel, Ring

ENV = "KOWR_PARCEL_INDEX"
SCHEMA_VERSION = 1
MAX_POINT_CANDIDATES = 64


@contextmanager
def _open() -> Iterator[sqlite3.Connection | None]:
    configured = os.environ.get(ENV)
    if not configured:
        yield None
        return
    try:
        uri = Path(configured).resolve().as_uri()
        db = sqlite3.connect(f"{uri}?mode=ro&immutable=1", uri=True, timeout=0)
    except (OSError, ValueError, sqlite3.Error):
        yield None
        return
    try:
        version = db.execute("PRAGMA user_version").fetchone()
        yield db if version == (SCHEMA_VERSION,) else None
    finally:
        db.close()


def _with_source(db: sqlite3.Connection, parcel: Parcel) -> Parcel:
    try:
        row = db.execute("SELECT value FROM metadata WHERE key = 'source'").fetchone()
        source = json.loads(row[0]) if row is not None else None
    except (sqlite3.Error, ValueError, TypeError):
        return parcel
    return replace(parcel, source_url=source) if isinstance(source, str) and source else parcel


def _source_row(payload: str | bytes) -> str:
    return zlib.decompress(payload).decode("utf-8") if isinstance(payload, bytes) else payload


def by_id(parcel_id: str) -> Parcel | None:
    """Return a positive local ID match. Absence is left to the online provider."""
    from .uldk import UldkError, _parse_row

    try:
        with _open() as db:
            if db is None:
                return None
            rows = db.execute(
                "SELECT DISTINCT source_row FROM parcels WHERE id = ? LIMIT 2", (parcel_id,)
            ).fetchall()
            if rows and (len(rows) == 1 or rows[0] == rows[1]):
                parcel = _parse_row(_source_row(rows[0][0]))
                if parcel.id == parcel_id:
                    return _with_source(db, parcel)
    except (sqlite3.Error, UldkError, ValueError, TypeError, zlib.error):
        return None
    return None


def _position(ring: Ring, x: float, y: float) -> int:
    """Return 0 outside, 1 inside or 2 on the boundary of the ring."""
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        dx, dy = bx - ax, by - ay
        px, py = x - ax, y - ay
        if (
            min(ax, bx) <= x <= max(ax, bx)
            and min(ay, by) <= y <= max(ay, by)
            and abs(dx * py - dy * px) <= 1e-12 * (abs(dx) + abs(dy))
        ):
            return 2
        if (ay > y) != (by > y) and x < ax + dx * (y - ay) / dy:
            inside = not inside
    return int(inside)


def _parcel_position(parcel: Parcel, lon: float, lat: float) -> int:
    for shell, *holes in parcel.polygons:
        outer = _position(shell, lon, lat)
        if outer == 2:
            return 2
        if outer == 1:
            inner = max((_position(hole, lon, lat) for hole in holes), default=0)
            if inner == 2:
                return 2
            if inner == 0:
                return 1
    return 0


def at_point(lon: float, lat: float) -> Parcel | None:
    """Match an unambiguous interior point. The source resolves edges/overlaps."""
    from .uldk import UldkError, _parse_row

    if not (math.isfinite(lon) and math.isfinite(lat)):
        return None
    # Match the existing ULDK request's coordinate precision.
    lon, lat = round(lon, 7), round(lat, 7)
    query = """SELECT p.source_row FROM parcel_bounds AS b
               CROSS JOIN parcels AS p ON p.rowid = b.rowid
               WHERE b.min_lon <= ? AND b.max_lon >= ?
                 AND b.min_lat <= ? AND b.max_lat >= ?
               LIMIT ?"""
    try:
        with _open() as db:
            if db is None:
                return None
            rows = db.execute(query, (lon, lon, lat, lat, MAX_POINT_CANDIDATES + 1)).fetchall()
            if len(rows) > MAX_POINT_CANDIDATES:
                return None
            found = None
            for row in rows:
                parcel = _parse_row(_source_row(row[0]))
                position = _parcel_position(parcel, lon, lat)
                if position == 2:
                    return None
                if position == 1:
                    if found is not None and found != parcel:
                        return None
                    found = parcel
            return _with_source(db, found) if found is not None else None
    except (sqlite3.Error, UldkError, ValueError, TypeError, zlib.error):
        return None
