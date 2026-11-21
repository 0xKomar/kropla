"""Read-only R*Tree access to a prepared national BDOT10k snapshot."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from shapely import from_wkb

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE classes (code TEXT PRIMARY KEY, rows INTEGER NOT NULL);
CREATE TABLE features (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL, geometry BLOB NOT NULL, attrs TEXT NOT NULL
);
CREATE VIRTUAL TABLE bounds USING rtree(id, west, east, south, north);
CREATE TABLE metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class PreparedBdotUnavailable(RuntimeError):
    """The selected snapshot is missing, incomplete or unreadable."""


@contextmanager
def open_index(path: Path, classes: tuple[str, ...]):
    try:
        uri = path.resolve().as_uri()
        with closing(sqlite3.connect(f"{uri}?mode=ro&immutable=1", uri=True)) as db:
            version = db.execute("PRAGMA user_version").fetchone()
            if version != (SCHEMA_VERSION,):
                raise PreparedBdotUnavailable(
                    "Unsupported version of prepared BDOT10k."
                )
            available = {row[0] for row in db.execute("SELECT code FROM classes")}
            if available != set(classes):
                raise PreparedBdotUnavailable(
                    "Prepared BDOT10k is missing one or more classes."
                )
            yield db
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise PreparedBdotUnavailable(
            f"Cannot read prepared BDOT10k at {path}."
        ) from exc


def search(path: Path, classes: tuple[str, ...], window):
    """Look up bounding-box candidates, then test exact geometry in EPSG:2180."""
    west, south, east, north = window.bounds
    sql = """
        SELECT f.code, f.geometry, f.attrs FROM bounds r CROSS JOIN features f ON f.id = r.id
        WHERE r.west <= ? AND r.east >= ? AND r.south <= ? AND r.north >= ?
        ORDER BY f.id
    """
    with open_index(path, classes) as db:
        for code, blob, attrs in db.execute(sql, (east, west, north, south)):
            geometry = from_wkb(blob)
            if geometry.intersects(window):
                yield code, geometry, json.loads(attrs)
