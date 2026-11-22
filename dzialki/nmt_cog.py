"""Export and read lossless, versioned 1 m NMT regions as tiled GeoTIFFs."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx
import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.shutil import copy as copy_raster
from rasterio.transform import from_origin
from rasterio.windows import Window

from . import terrain

ENCODING = "nmt-float32-cog-v1"
HEIGHT_DATUM = terrain.NATIVE_HEIGHT_DATUM


class CogSourceError(RuntimeError):
    """The optional range-addressable source failed validation or retrieval."""


def _object_name(sheet: dict) -> str:
    return hashlib.sha256(sheet["url_do_pobrania"].encode()).hexdigest() + ".tif"


def _is_native_1m(sheet: dict) -> bool:
    return terrain._compatible_sheet(sheet) and terrain._sheet_rank(sheet)[0] == 1.0


def _digest(path: Path) -> str:
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def _decode_centimetres(data, offset_cm):
    decoded = ((data.astype(np.float64) + offset_cm) / 100).astype(np.float32)
    decoded[data == 65535] = np.nan
    return decoded


def _encode_centimetres(grid):
    finite = np.isfinite(grid)
    if not finite.any():
        return grid, None
    cm = np.rint(grid[finite].astype(np.float64) * 100)
    low = int(cm.min())
    if cm.max() - low >= 65535:
        return grid, None
    packed = np.full(grid.shape, 65535, dtype=np.uint16)
    packed[finite] = cm - low
    if not np.array_equal(_decode_centimetres(packed, low), grid, equal_nan=True):
        return grid, None
    return packed, low


def _elevation(src, sheet, window=None):
    west, north, width, height = sheet["cog_grid"]
    offset = sheet.get("cog_offset_cm")
    tags = src.tags()
    if (
        src.count != 1
        or src.crs is None
        or src.crs.to_epsg() != 2180
        or src.transform != from_origin(west, north, 1, 1)
        or (src.width, src.height) != (width, height)
        or src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG"
        or tags.get("height_datum") != HEIGHT_DATUM
        or tags.get("source_url") != sheet["url_do_pobrania"]
    ):
        raise CogSourceError(
            "Prepared COG does not match its native grid and provenance"
        )
    if offset is None:
        if src.dtypes != ("float32",) or src.nodata is None or not np.isnan(src.nodata):
            raise CogSourceError("Invalid Float32 data in the prepared COG")
        return src.read(1, window=window)
    if (
        type(offset) is not int
        or src.dtypes != ("uint16",)
        or src.nodata != 65535
        or tags.get("offset_cm") != str(offset)
        or src.scales != (0.01,)
        or src.offsets != (offset / 100,)
    ):
        raise CogSourceError("Invalid lossless centimetre scale in the prepared COG")
    return _decode_centimetres(src.read(1, window=window), offset)


def export_region(
    prepared: Path,
    output: Path,
    *,
    min_free_bytes: int = 0,
    integer_centimetres: bool = False,
    gzip_originals: bool = False,
    manifest: dict | None = None,
) -> Path:
    """Convert the validated published region without reprojecting or resampling."""
    if manifest is None:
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
            name = _object_name(sheet)
            existing = output / name
            sheet["cog_grid"] = [west, north, width, height]
            if existing.exists():
                with rasterio.open(existing) as candidate:
                    offset_cm = candidate.tags().get("offset_cm")
                    if offset_cm is not None:
                        sheet["cog_offset_cm"] = int(offset_cm)
                    if not np.array_equal(
                        _elevation(candidate, sheet), grid, equal_nan=True
                    ):
                        raise ValueError(
                            f"Existing COG differs from the prepared original: {name}"
                        )
            else:
                if (
                    shutil.disk_usage(output).free
                    < min_free_bytes + 2 * grid.nbytes + 1_048_576
                ):
                    raise OSError(
                        f"Insufficient disk space above the watermark for {name}"
                    )
                payload, offset = (
                    _encode_centimetres(grid) if integer_centimetres else (grid, None)
                )
                nodata = np.nan if offset is None else 65535
                intermediate = staging / "source.tif"
                with rasterio.open(
                    intermediate,
                    "w",
                    driver="GTiff",
                    count=1,
                    dtype=payload.dtype,
                    width=width,
                    height=height,
                    transform=transform,
                    crs="EPSG:2180",
                    nodata=nodata,
                ) as dst:
                    dst.write(payload, 1)
                    dst.update_tags(
                        source_url=sheet["url_do_pobrania"], height_datum=HEIGHT_DATUM
                    )
                    if offset is not None:
                        dst.scales = (0.01,)
                        dst.offsets = (offset / 100,)
                        dst.update_tags(offset_cm=str(offset))
                        sheet["cog_offset_cm"] = offset
                product = staging / name
                copy_raster(
                    intermediate,
                    product,
                    driver="COG",
                    compress="ZSTD",
                    level=6,
                    predictor="FLOATING_POINT" if offset is None else "STANDARD",
                    blocksize=256,
                    overviews="NONE",
                )
                with rasterio.open(product) as dataset:
                    if not np.array_equal(
                        grid, _elevation(dataset, sheet), equal_nan=True
                    ):
                        raise ValueError(
                            "COG round trip changed the original source grid"
                        )
                product.replace(existing)
            sheet["cog_sha256"] = _digest(existing)
            sheet["cog_bytes"] = existing.stat().st_size
            if gzip_originals:
                from . import nmt_gzip

                identity = name[:16]
                archive = prepared / f"{sheet['godlo']}_{sheet['year']}_{identity}.asc"
                sheet.update(nmt_gzip.pack_archive(sheet, archive, output))
    manifest["encoding"] = ENCODING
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
    if os.environ.get("KOWR_NMT_TRANSFER") == "gzip":
        from . import nmt_gzip

        try:
            grid = nmt_gzip.read_window(sheet, base_url, rs, cs)
        except (
            httpx.HTTPError,
            OSError,
            EOFError,
            zlib.error,
            terrain.CorruptNmtArchive,
        ) as error:
            raise CogSourceError("Prepared gzip archive could not be read") from error
    else:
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
            grid = _elevation(
                src,
                sheet,
                window=Window(
                    cs.start, rs.start, cs.stop - cs.start, rs.stop - rs.start
                ),
            )
    return (
        slice(rs.start - row, rs.stop - row),
        slice(cs.start - col, cs.stop - col),
    ), grid


def validate_base(base_url: str) -> str:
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
    return base_url.rstrip("/")


def load_window(area, manifest_path: Path, base_url: str):
    """Return a complete native window, or allow the caller to use the archive path."""
    origin = validate_base(base_url)
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("encoding") != ENCODING:
        raise CogSourceError("Unknown prepared COG region encoding")
    selected = terrain._select_region_sheets(manifest, area)
    return assemble_window(area, [(sheet, origin) for sheet in selected])


def assemble_window(area, inputs, *, check_ties=False):
    if not inputs or not all(_is_native_1m(sheet) for sheet, _ in inputs):
        return None
    x0, y0, east, north = area
    grid = np.full((round(north - y0), round(east - x0)), np.nan)
    owners = np.full(grid.shape, -1, dtype=np.int16) if check_ties else None
    ranks = {
        rank: n
        for n, rank in enumerate(
            dict.fromkeys(terrain._sheet_rank(sheet) for sheet, _ in inputs)
        )
    }
    used = []
    try:
        with ThreadPoolExecutor(max_workers=4) as workers:
            parts = workers.map(
                lambda item: _read_part(*item, area, grid.shape),
                inputs,
            )
            for (sheet, _), part in zip(inputs, parts, strict=True):
                if part is None:
                    continue
                target, blocks = part
                patch = grid[target]
                finite = np.isfinite(blocks)
                filled = np.isnan(patch) & finite
                if owners is not None:
                    priority = ranks[terrain._sheet_rank(sheet)]
                    owners_patch = owners[target]
                    if np.any((owners_patch == priority) & finite & (patch != blocks)):
                        raise CogSourceError(
                            "Regional NMT sources disagree at equal priority"
                        )
                    owners_patch[filled] = priority
                if filled.any():
                    np.copyto(patch, blocks, where=filled)
                    used.append(sheet)
    except RasterioError as error:
        raise CogSourceError("The prepared COG range read failed") from error
    if not np.isfinite(grid).all():
        return None
    delivery = os.environ.get("KOWR_NMT_TRANSFER")
    if delivery in {"gzip", "cog"}:
        logging.getLogger(__name__).info(
            "native NMT delivery=%s sheets=%d shape=%s", delivery, len(used), grid.shape
        )
    return grid, x0, north, 1.0, terrain._dem_meta(used)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path, help="Directory from dzialki.nmt_region")
    parser.add_argument("output", type=Path, help="New directory for this COG version")
    parser.add_argument(
        "--min-free-gib", type=float, default=0, help="Disk space to keep free"
    )
    parser.add_argument(
        "--integer-centimetres",
        action="store_true",
        help="Use compact centimetre cells only if they reproduce the original Float32 grid exactly",
    )
    parser.add_argument(
        "--gzip-originals",
        action="store_true",
        help="Include checksum-verified whole archives for gzip delivery comparisons",
    )
    args = parser.parse_args()
    if not np.isfinite(args.min_free_gib) or args.min_free_gib < 0:
        parser.error("--min-free-gib must be finite and nonnegative")
    print(
        export_region(
            args.prepared,
            args.output,
            min_free_bytes=int(args.min_free_gib * 1024**3),
            integer_centimetres=args.integer_centimetres,
            gzip_originals=args.gzip_originals,
        )
    )


if __name__ == "__main__":
    main()
