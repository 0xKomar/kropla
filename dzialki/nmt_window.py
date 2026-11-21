"""Fetch a small GUGiK NMT elevation window in EPSG:2180."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import numpy as np

_ENDPOINT = (
    "https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WCS/DigitalTerrainModel"
)
_COVERAGE = "DTM_PL-EVRF2007-NH"
_MAX_CELLS = 1_000_000


class NmtWindowError(RuntimeError):
    """The NMT source did not yield a complete numeric window."""


@dataclass(frozen=True)
class NmtWindow:
    elevation_m: np.ndarray
    west: int
    north: int
    spacing_m: int
    source_url: str
    cache_hit: bool


def _decode(
    payload: bytes, bounds: tuple[int, int, int, int], spacing_m: int
) -> np.ndarray:
    west, south, east, north = bounds
    width, height = (east - west) // spacing_m, (north - south) // spacing_m
    with io.BytesIO(payload) as stream:
        try:
            for key, expected in (
                (b"ncols", width),
                (b"nrows", height),
                (b"xllcorner", west),
                (b"yllcorner", south),
                (b"cellsize", spacing_m),
            ):
                actual_key, actual = stream.readline().split()
                if actual_key.lower() != key or not math.isclose(
                    float(actual), expected, rel_tol=0, abs_tol=1e-4
                ):
                    raise NmtWindowError(
                        "Unexpected NMT grid origin, extent or spacing"
                    )

            position = stream.tell()
            line = stream.readline().split(maxsplit=1)
            nodata = -9999.0
            if line and line[0].lower() == b"nodata_value":
                nodata = float(line[1])
            else:
                stream.seek(position)
            grid = np.loadtxt(stream, dtype=np.float32, ndmin=2)
        except (ValueError, IndexError) as error:
            raise NmtWindowError("Invalid NMT ASCII grid") from error

    if (
        grid.shape != (height, width)
        or not np.isfinite(grid).all()
        or (grid == nodata).any()
    ):
        raise NmtWindowError("Incomplete NMT elevation coverage")
    return grid


def fetch_nmt_window(
    parcel_bounds: tuple[float, float, float, float],
    *,
    buffer_m: float = 300,
    spacing_m: int = 5,
    cache_dir: Path | None = None,
) -> NmtWindow:
    """Read a complete north-up window around bounds in easting/northing metres.

    The grid has requested EPSG:2180 coordinates and PL-EVRF2007-NH heights.
    Its output spacing does not establish the native spacing or source date.
    """
    west, south, east, north = parcel_bounds
    if (
        not all(map(math.isfinite, (*parcel_bounds, buffer_m)))
        or west >= east
        or south >= north
        or buffer_m < 0
        or spacing_m not in (1, 5)
    ):
        raise ValueError(
            "Supply ordered EPSG:2180 bounds, a non-negative buffer and 1 or 5 m spacing"
        )
    bounds = (
        math.floor((west - buffer_m) / spacing_m) * spacing_m,
        math.floor((south - buffer_m) / spacing_m) * spacing_m,
        math.ceil((east + buffer_m) / spacing_m) * spacing_m,
        math.ceil((north + buffer_m) / spacing_m) * spacing_m,
    )
    west, south, east, north = bounds
    width, height = (east - west) // spacing_m, (north - south) // spacing_m
    if width * height > _MAX_CELLS:
        raise ValueError("Requested window exceeds one million cells")

    query = urlencode(
        {
            "SERVICE": "WCS",
            "VERSION": "1.0.0",
            "REQUEST": "GetCoverage",
            "COVERAGE": _COVERAGE,
            "CRS": "EPSG:2180",
            "RESPONSE_CRS": "EPSG:2180",
            "FORMAT": "AAIGRID",
            "BBOX": ",".join(map(str, bounds)),
            "WIDTH": width,
            "HEIGHT": height,
        }
    )
    url = f"{_ENDPOINT}?{query}"
    path = (
        None
        if cache_dir is None
        else cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.asc"
    )
    hit = path is not None and path.is_file()
    if path is not None and hit:
        payload = path.read_bytes()
    else:
        try:
            payload = subprocess.run(
                [
                    "curl",
                    "--disable",
                    "--silent",
                    "--show-error",
                    "--fail",
                    "--connect-timeout",
                    "5",
                    "--max-time",
                    "25",
                    "--max-filesize",
                    "24000000",
                    url,
                ],
                capture_output=True,
                timeout=26,
                check=True,
            ).stdout
        except (OSError, subprocess.SubprocessError) as error:
            raise NmtWindowError(
                "GUGiK NMT window download failed or timed out"
            ) from error

    grid = _decode(payload, bounds, spacing_m)
    if path is not None and not hit:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staging:
            temporary = Path(staging.name)
            try:
                staging.write(payload)
                staging.close()
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

    return NmtWindow(grid, west, north, spacing_m, url, hit)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "bounds",
        type=float,
        nargs=4,
        metavar="BOUND",
        help="Parcel bounds as west south east north in EPSG:2180 metres",
    )
    parser.add_argument("--buffer", type=float, default=300)
    parser.add_argument("--spacing", type=int, choices=(1, 5), default=5)
    parser.add_argument("--cache-dir", type=Path)
    args = parser.parse_args()
    try:
        window = fetch_nmt_window(
            tuple(args.bounds),
            buffer_m=args.buffer,
            spacing_m=args.spacing,
            cache_dir=args.cache_dir,
        )
    except (ValueError, OSError, NmtWindowError) as error:
        parser.exit(1, f"{error}\n")
    grid = window.elevation_m
    print(
        json.dumps(
            {
                "width": grid.shape[1],
                "height": grid.shape[0],
                "west": window.west,
                "north": window.north,
                "spacing_m": window.spacing_m,
                "min_elevation_m": float(grid.min()),
                "max_elevation_m": float(grid.max()),
                "horizontal_crs": "EPSG:2180",
                "vertical_datum": "PL-EVRF2007-NH",
                "source_vintage": None,
                "source_url": window.source_url,
                "cache_hit": window.cache_hit,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
