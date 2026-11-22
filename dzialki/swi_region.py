"""Read-only report lookup for the official CLMS European 1 km SWI grid."""
from __future__ import annotations

import math
import os
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Literal, TypedDict

MAX_AGE_DAYS = 7
STEPS_PER_DEGREE = 112
WEST, SOUTH, EAST, NORTH = -11, 35, 50, 72
WIDTH, HEIGHT = 6832, 4144
SCHEMA_VERSION = 1
CACHE_ENV = "KOWR_SWI_CACHE"
MINIMUM_QFLAG = {"010": 45, "020": 53}
CLMS_ATTRIBUTION = "Contains modified Copernicus Land Monitoring Service information"
CLMS_POLICY = "https://land.copernicus.eu/en/data-policy"
Reason = Literal["unconfigured", "cache_unavailable", "outside_coverage", "no_qualified_observation"]


class Cell(TypedDict):
    id: str
    longitude: float
    latitude: float
    bounds: list[float]


class Observation(TypedDict):
    observed_date: str
    swi010: float | None
    swi020: float | None
    qflag010: float | None
    qflag020: float | None
    ssf: int


class Snapshot(TypedDict):
    status: Literal["available", "unavailable"]
    reason: Reason | None
    requested_date: str
    observed_date: str | None
    collection: str | None
    version: str | None
    source_url: str | None
    cell: Cell | None
    swi010: float | None
    swi020: float | None
    qflag010: float | None
    qflag020: float | None
    ssf: int | None
    recent: list[Observation]


def grid_index(lon: float, lat: float) -> tuple[int, int] | None:
    """Column then row of the containing native cell, with half-open bounds."""
    if not (WEST <= lon < EAST and SOUTH < lat <= NORTH):
        return None
    return math.floor((lon - WEST) * STEPS_PER_DEGREE), math.floor((NORTH - lat) * STEPS_PER_DEGREE)


def grid_cell(column: int, row: int) -> Cell:
    west = WEST + column / STEPS_PER_DEGREE
    east = WEST + (column + 1) / STEPS_PER_DEGREE
    north = NORTH - row / STEPS_PER_DEGREE
    south = NORTH - (row + 1) / STEPS_PER_DEGREE
    return {
        "id": f"CEURO:{column}:{row}",
        "longitude": (west + east) / 2,
        "latitude": (south + north) / 2,
        "bounds": [west, south, east, north],
    }


def _qualified(row: sqlite3.Row) -> Observation | None:
    if row["ssf"] != 1:
        return None
    swi = {
        band: row[f"swi{band}"]
        if row[f"qflag{band}"] is not None and row[f"qflag{band}"] >= minimum else None
        for band, minimum in MINIMUM_QFLAG.items()
    }
    if swi["010"] is None and swi["020"] is None:
        return None
    return {
        "observed_date": row["day"],
        "swi010": swi["010"],
        "swi020": swi["020"],
        "qflag010": row["qflag010"],
        "qflag020": row["qflag020"],
        "ssf": row["ssf"],
    }


def latest(
    lon: float, lat: float, analysis: date, cache_path: str | Path | None = None
) -> Snapshot:
    """Read observations no later than the selected date from prepared data."""
    out: Snapshot = {
        "status": "unavailable", "reason": "unconfigured", "requested_date": analysis.isoformat(),
        "observed_date": None, "collection": None, "version": None, "source_url": None,
        "cell": None, "swi010": None, "swi020": None, "qflag010": None, "qflag020": None,
        "ssf": None, "recent": [],
    }
    path = cache_path if cache_path is not None else os.environ.get(CACHE_ENV)
    from . import swi_static

    use_static = path is None and cache_path is None and swi_static.ENV in os.environ
    if not path and not use_static:
        return out
    index = grid_index(lon, lat)
    if index is None:
        out["reason"] = "outside_coverage"
        return out
    if use_static:
        try:
            rows = swi_static.read_rows(index, analysis)
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            out["reason"] = "cache_unavailable"
            return out
        if rows is None:
            out["reason"] = "outside_coverage"
            return out
    else:
        try:
            uri = Path(path).resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as store:
                if store.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                    out["reason"] = "cache_unavailable"
                    return out
                store.row_factory = sqlite3.Row
                registered = store.execute(
                    "SELECT 1 FROM cells WHERE col = ? AND row = ?", index,
                ).fetchone()
                if not registered:
                    out["reason"] = "outside_coverage"
                    return out
                rows = store.execute(
                    """
                    SELECT day, collection, version, source_url, swi010, swi020, qflag010, qflag020, ssf
                    FROM observations WHERE col = ? AND row = ? AND day BETWEEN ? AND ?
                    ORDER BY day DESC
                    """,
                    (*index, (analysis - timedelta(days=MAX_AGE_DAYS)).isoformat(), analysis.isoformat()),
                ).fetchall()
        except (OSError, sqlite3.Error, ValueError):
            out["reason"] = "cache_unavailable"
            return out
    out["cell"] = grid_cell(*index)
    out["reason"] = "no_qualified_observation"
    for row in rows:
        observation = _qualified(row)
        if observation is None:
            continue
        if out["status"] == "unavailable":
            out.update(
                status="available", reason=None, collection=row["collection"],
                version=row["version"], source_url=row["source_url"],
            )
            out.update(observation)
        if row["collection"] == out["collection"] and row["version"] == out["version"]:
            out["recent"].append(observation)
    out["recent"].reverse()
    return out
