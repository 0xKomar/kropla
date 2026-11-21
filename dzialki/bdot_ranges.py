"""Fetch the source ZIP directory and exact members needed by the BDOT loader."""
from __future__ import annotations

import re
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

_TAIL_BYTES = 128 * 1024
_MAX_GAP_BYTES = 96 * 1024
_CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")


class RangeUnavailable(Exception):
    """The source cannot supply a consistent subset of the archive."""


def _get_range(url: str, value: str, etag: str | None = None) -> tuple[int, int, int, str, bytes]:
    headers = {"Range": value, "Accept-Encoding": "identity"}
    if etag:
        headers["If-Match"] = etag
    with requests.get(url, headers=headers, stream=True, timeout=(4, 8)) as response:
        received_etag = response.headers.get("ETag")
        match = _CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
        if (response.status_code != 206 or match is None or not received_etag
                or received_etag.startswith("W/") or (etag and received_etag != etag)):
            raise RangeUnavailable(f"inconsistent HTTP range ({response.status_code})")
        start, end, length = map(int, match.groups())
        data = response.content
    if not 0 <= start <= end < length or len(data) != end - start + 1:
        raise RangeUnavailable("invalid or truncated HTTP range")
    return start, end, length, received_etag, data


def _spans(archive: zipfile.ZipFile, codes: tuple[str, ...], tail_start: int) -> list[tuple[int, int]]:
    members = sorted(archive.infolist(), key=lambda member: member.header_offset)
    suffixes = tuple(f"OT_{code}.{ext}".upper() for code in codes for ext in ("shp", "shx", "dbf"))
    spans = []
    for member, next_member in zip(members, members[1:] + [None]):
        if not member.filename.upper().endswith(suffixes):
            continue
        # The next member starts after this local header, payload and optional descriptor.
        end = next_member.header_offset if next_member is not None else archive.start_dir
        if member.header_offset < tail_start:
            spans.append((member.header_offset, min(end, tail_start)))
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start - merged[-1][1] <= _MAX_GAP_BYTES:
            merged[-1] = merged[-1][0], end
        else:
            merged.append((start, end))
    if not merged and not any(member.filename.upper().endswith(suffixes) for member in members):
        raise RangeUnavailable("archive has no recognized BDOT members")
    return merged


def fetch_members(url: str, path: Path, codes: tuple[str, ...]) -> None:
    """Publish a sparse ZIP from one validated official object revision."""
    tail_start, tail_end, length, etag, tail = _get_range(url, f"bytes=-{_TAIL_BYTES}")
    if tail_end != length - 1 or tail_start != max(0, length - _TAIL_BYTES):
        raise RangeUnavailable("response does not contain the expected ZIP tail")

    def fetch(span: tuple[int, int]) -> tuple[int, bytes]:
        start, end = span
        got_start, got_end, got_length, _, data = _get_range(url, f"bytes={start}-{end - 1}", etag)
        if (got_start, got_end, got_length) != (start, end - 1, length):
            raise RangeUnavailable("archive changed or returned an unexpected range")
        return start, data

    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as tmp:
        temp_path = Path(tmp.name)
        try:
            tmp.seek(tail_start)
            tmp.write(tail)
            tmp.flush()
            with zipfile.ZipFile(temp_path) as archive:
                spans = _spans(archive, codes, tail_start)
            with ThreadPoolExecutor(max_workers=4) as workers:
                for offset, data in workers.map(fetch, spans):
                    tmp.seek(offset)
                    tmp.write(data)
            tmp.flush()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)
