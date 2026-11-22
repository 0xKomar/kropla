"""Whole-archive lossless gzip delivery for paired native NMT measurements."""

from __future__ import annotations

import gzip
import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

import httpx

from . import terrain

MAX_ARCHIVE_BYTES = 256 * 1024**2


def _name(sheet):
    return hashlib.sha256(sheet["url_do_pobrania"].encode()).hexdigest() + ".gz"


def pack_archive(sheet, source: Path, directory: Path):
    """Publish gzip of the exact archive and return integrity metadata."""
    destination = directory / _name(sheet)
    if not 0 < source.stat().st_size <= MAX_ARCHIVE_BYTES:
        raise ValueError("Native archive exceeds the gzip delivery limit")

    def pack(stream):
        with (
            source.open("rb") as handle,
            gzip.GzipFile(
                filename="",
                mode="wb",
                compresslevel=6,
                fileobj=stream,
                mtime=0,
            ) as encoded,
        ):
            shutil.copyfileobj(handle, encoded)

    terrain._replace_file(destination, pack)
    meta = {}
    for prefix, path in (("gzip", destination), ("archive", source)):
        meta[prefix + "_bytes"] = path.stat().st_size
        with path.open("rb") as handle:
            meta[prefix + "_sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
    return meta


def _checked_copy(chunks, output, sheet, prefix):
    size = sheet[prefix + "_bytes"]
    if type(size) is not int or not 0 < size <= MAX_ARCHIVE_BYTES:
        raise ValueError("Invalid gzip delivery byte budget")
    digest = hashlib.sha256()
    received = 0
    for chunk in chunks:
        received += len(chunk)
        if received > size:
            raise ValueError("Native archive exceeded its manifest size")
        digest.update(chunk)
        output.write(chunk)
    if received != size or digest.hexdigest() != sheet[prefix + "_sha256"]:
        raise ValueError("Native archive failed its integrity check")


def read_window(sheet, base_url, rows, cols):
    with TemporaryDirectory() as temp:
        packed = Path(temp) / "source.gz"
        archive = Path(temp) / "source"
        with httpx.stream(
            "GET",
            f"{base_url}/{_name(sheet)}",
            headers={"Accept-Encoding": "identity"},
            timeout=httpx.Timeout(30, connect=4),
        ) as response:
            response.raise_for_status()
            with packed.open("wb") as output:
                _checked_copy(response.iter_raw(), output, sheet, "gzip")
        with gzip.open(packed, "rb") as source, archive.open("wb") as output:
            _checked_copy(
                iter(lambda: source.read(65536), b""), output, sheet, "archive"
            )
        try:
            if terrain._archive_format(sheet["url_do_pobrania"]) == "xyz":
                hdr, grid = terrain._parse_xyz(archive, 1.0)
            else:
                hdr, grid = terrain._parse_ascii(archive)
        except BadZipFile as error:
            raise ValueError("Invalid native XYZ ZIP") from error
        if (
            hdr["cellsize"] != 1.0
            or [*terrain._sheet_origin(hdr), grid.shape[1], grid.shape[0]]
            != sheet["cog_grid"]
        ):
            raise ValueError("Gzip archive does not match its native grid")
        return grid[rows, cols].copy()
