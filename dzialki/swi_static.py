"""Read one immutable, compact SWI time window from a published static dataset."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .swi_region import HEIGHT, MAX_AGE_DAYS, WIDTH

ENV = "PARCELS_SWI_STATIC_URL"
FORMAT = 1
STRIDE = 5
MISSING = 255
UNREGISTERED = 254
MAX_PACK_BYTES = 16 * 1024**2
MAX_RAW_BYTES = 64 * 1024**2
PACK_NAME = re.compile(r"window-\d{4}-\d{2}-\d{2}\.bin\.gz")


def _read(directory, name, limit):
    url = urlsplit(directory)
    if "://" in directory:
        local = url.scheme == "http" and url.hostname in {"127.0.0.1", "::1", "localhost"}
        if (
            not (url.scheme == "https" or local) or url.username or url.query or url.fragment
        ):
            raise ValueError("SWI static source must use HTTPS or localhost")
        expected = directory.rstrip("/") + "/" + name
        with urlopen(Request(expected, headers={"Accept-Encoding": "identity"}), timeout=4) as response:
            if response.geturl() != expected or response.status != 200:
                raise ValueError("Unexpected SWI transport")
            payload = response.read(limit + 1)
    else:
        with (Path(directory) / name).open("rb") as stream:
            payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Unexpected SWI payload size")
    return payload


def read_rows(index, analysis):
    """Return newest-first raw observations, or None for a location outside the dataset."""
    directory = os.environ[ENV]
    manifest = json.loads(_read(directory, "manifest.json", 512 * 1024))
    if manifest["format"] != FORMAT:
        raise ValueError("Unsupported SWI static format")
    col, row = index
    west, north, width, height = manifest["grid"]
    if not (0 <= west < west + width <= WIDTH and 0 <= north < north + height <= HEIGHT):
        raise ValueError("Invalid SWI static grid")
    if not (west <= col < west + width and north <= row < north + height):
        return None
    cutoff = analysis - timedelta(days=MAX_AGE_DAYS)
    keys = [key for key in manifest["windows"] if cutoff <= date.fromisoformat(key) <= analysis]
    if not keys:
        return []
    latest = max(keys)
    package = manifest["windows"][latest]
    alias = package["file"]
    size, days = package["bytes"], package["days"]
    if (
        type(size) is not int
        or not 0 < size <= MAX_PACK_BYTES
        or not PACK_NAME.fullmatch(alias)
        or not 0 < len(days) <= MAX_AGE_DAYS + 1
        or sorted({record["day"] for record in days}) != [record["day"] for record in days]
        or days[-1]["day"] != latest
    ):
        raise ValueError("Invalid SWI window metadata")
    packed = _read(directory, alias, size)
    if len(packed) != size or hashlib.sha256(packed).hexdigest() != package["sha256"]:
        raise ValueError("SWI pack checksum does not match")
    layer = width * height * STRIDE
    expected = layer * len(days)
    if expected > MAX_RAW_BYTES:
        raise ValueError("SWI window expands beyond its budget")
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as archive:
        values = archive.read(expected + 1)
    if len(values) != expected:
        raise ValueError("Unexpected SWI window length")
    offset = ((row - north) * width + (col - west)) * STRIDE
    results = []
    for i in range(len(days) - 1, -1, -1):
        evidence = days[i]
        observed = date.fromisoformat(evidence["day"])
        start = i * layer + offset
        cell = values[start : start + STRIDE]
        if cell[0] == UNREGISTERED:
            return None
        if not cutoff <= observed <= analysis:
            continue
        a, b, qa, qb, state = (None if encoded == MISSING else encoded for encoded in cell)
        results.append({
            **evidence,
            "swi010": a / 2 if a is not None else None,
            "swi020": b / 2 if b is not None else None,
            "qflag010": qa / 2 if qa is not None else None,
            "qflag020": qb / 2 if qb is not None else None,
            "ssf": state,
        })
    return results
