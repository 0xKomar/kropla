"""Export and read lossless, versioned 1 m NMT regions as tiled GeoTIFFs."""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.shutil import copy as copy_raster
from rasterio.transform import from_origin
from rasterio.windows import Window

from . import terrain

HEIGHT_DATUM = "PL-EVRF2007-NH"


class CogSourceError(RuntimeError):
    """The optional range-addressable source failed validation or retrieval."""


def _object_name(sheet: dict) -> str:
    return hashlib.sha256(sheet["url_do_pobrania"].encode()).hexdigest() + ".tif"


def _is_native_1m(sheet: dict) -> bool:
    return (
        terrain._sheet_rank(sheet)[0] == 1.0
        and sheet.get("uklad_xy") == "PL-1992"
        and sheet.get("uklad_h") == HEIGHT_DATUM
    )


def export_region(prepared: Path, output: Path) -> Path:
    """Convert the validated published region without reprojecting or resampling."""
    manifest = json.loads((prepared / "index.json").read_text())
    if manifest["version"] != 1 or not manifest["sheets"]:
        raise ValueError("Expected a nonempty regional NMT index version 1")
    sheets = manifest["sheets"]
    if not all(_is_native_1m(sheet) for sheet in sheets):
        raise ValueError(
            "COG regions currently require only 1 m PL-1992 EVRF2007 source sheets"
        )
    output.mkdir(parents=True, exist_ok=True)
    index = output / "index.json"
    if index.exists():
        raise ValueError("Export to a new directory for each region version")
    with TemporaryDirectory(dir=output) as work:
        staging = Path(work)
        for sheet in sheets:
            hdr, grid = terrain._read_sheet(sheet, raw=prepared, local_only=True)
            if hdr["cellsize"] != 1.0:
                raise ValueError("Unexpected grid spacing in prepared 1 m source")
            west, north = terrain._sheet_origin(hdr)
            height, width = grid.shape
            transform = from_origin(west, north, 1.0, 1.0)
            intermediate = staging / "source.tif"
            with rasterio.open(
                intermediate,
                "w",
                driver="GTiff",
                count=1,
                dtype="float32",
                width=width,
                height=height,
                transform=transform,
                crs="EPSG:2180",
                nodata=np.nan,
            ) as dst:
                dst.write(grid, 1)
                dst.update_tags(
                    source_url=sheet["url_do_pobrania"], height_datum=HEIGHT_DATUM
                )
            name = _object_name(sheet)
            product = staging / name
            copy_raster(
                intermediate,
                product,
                driver="COG",
                compress="ZSTD",
                level=6,
                predictor="FLOATING_POINT",
                blocksize=256,
                overviews="NONE",
            )
            with rasterio.open(product) as dataset:
                if not np.array_equal(grid, dataset.read(1), equal_nan=True):
                    raise ValueError("COG round trip changed the original source grid")
            product.replace(output / name)
            sheet["cog_grid"] = [west, north, width, height]
    manifest["encoding"] = "nmt-float32-cog-v1"
    terrain._replace_file(index, lambda out: out.write(json.dumps(manifest).encode()))
    return index


def _read_part(sheet, base_url, area, shape):
    x0, _, _, north = area
    west, top, width, height = sheet["cog_grid"]
    row, col = round(top - north), round(x0 - west)
    ny, nx = shape
    rs = slice(max(row, 0), min(row + ny, height))
    cs = slice(max(col, 0), min(col + nx, width))
    if rs.stop <= rs.start or cs.stop <= cs.start:
        return None
    url = f"/vsicurl/{base_url}/{_object_name(sheet)}"
    with (
        rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_CONNECTTIMEOUT="3",
            GDAL_HTTP_TIMEOUT="5",
            GDAL_HTTP_MAX_RETRY="0",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            GDAL_HTTP_MULTIRANGE="SERIAL",
            CPL_VSIL_CURL_USE_HEAD="YES",
        ),
        rasterio.open(url) as src,
    ):
        tags = src.tags()
        if (
            src.count != 1
            or src.dtypes != ("float32",)
            or src.crs is None
            or src.crs.to_epsg() != 2180
            or src.transform != from_origin(west, top, 1, 1)
            or (src.width, src.height) != (width, height)
            or src.nodata is None
            or not np.isnan(src.nodata)
            or src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG"
            or tags.get("height_datum") != HEIGHT_DATUM
            or tags.get("source_url") != sheet["url_do_pobrania"]
        ):
            raise CogSourceError(
                "Prepared COG does not match its native grid and provenance"
            )
        grid = src.read(
            1, window=Window(cs.start, rs.start, cs.stop - cs.start, rs.stop - rs.start)
        )
    return (
        slice(rs.start - row, rs.stop - row),
        slice(cs.start - col, cs.stop - col),
    ), grid


def load_window(area, manifest_path: Path, base_url: str):
    """Return a complete native window, or allow the caller to use the archive path."""
    origin = urlsplit(base_url)
    if (
        origin.scheme not in {"http", "https"}
        or not origin.hostname
        or origin.username
        or origin.password
        or origin.query
        or origin.fragment
    ):
        raise CogSourceError(
            "COG base URL must be an operator-configured HTTP(S) directory"
        )
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("encoding") != "nmt-float32-cog-v1":
        raise CogSourceError("Unknown prepared COG region encoding")
    selected = terrain._select_region_sheets(manifest, area)
    if not selected or not all(_is_native_1m(sheet) for sheet in selected):
        return None
    x0, y0, east, north = area
    grid = np.full((round(north - y0), round(east - x0)), np.nan)
    used = []
    try:
        with ThreadPoolExecutor(max_workers=4) as workers:
            parts = workers.map(
                lambda sheet: _read_part(sheet, base_url.rstrip("/"), area, grid.shape),
                selected,
            )
            for sheet, part in zip(selected, parts, strict=True):
                if part is None:
                    continue
                target, blocks = part
                patch = grid[target]
                filled = np.isnan(patch) & np.isfinite(blocks)
                if filled.any():
                    np.copyto(patch, blocks, where=filled)
                    used.append(sheet)
    except RasterioError as error:
        raise CogSourceError("The prepared COG range read failed") from error
    if not np.isfinite(grid).all():
        return None
    return grid, x0, north, 1.0, terrain._dem_meta(used)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path, help="Directory from dzialki.nmt_region")
    parser.add_argument("output", type=Path, help="New directory for this COG version")
    args = parser.parse_args()
    print(export_region(args.prepared, args.output))


if __name__ == "__main__":
    main()
