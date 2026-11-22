"""Download immutable GUGiK NMT archives using bounded, version-checked byte ranges."""

import json
import os
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import requests

from . import sources

PARTS = 4
SLOTS = threading.BoundedSemaphore(8)
MIN_SIZE = 4 * 1024**2
MAX_SIZE = 256 * 1024**2
CHUNK = 64 * 1024
ETAG = re.compile(r'"[!#-~\x80-\xff]*"')


class RangeUnavailable(ValueError):
    pass


def official(url):
    origin = urlsplit(url)
    return (
        origin.scheme == "https"
        and origin.netloc.lower() == "opendata.geoportal.gov.pl"
        and origin.path.startswith("/NumDaneWys/NMT/")
    )


def record(url, mode, method, status, count, ok, span=None):
    path = os.environ.get("KOWR_NMT_TRANSFER_LEDGER")
    if path:
        row = {
            "url": url,
            "mode": mode,
            "method": method,
            "status": status,
            "bytes": count,
            "ok": ok,
            "range": span,
        }
        with open(path, "ab", buffering=0) as log:
            log.write((json.dumps(row, separators=(",", ":")) + "\n").encode())


@contextmanager
def _request(url, method, mode, headers, **kwargs):
    response = None
    ok = False
    try:
        response = sources.SESSION.request(
            method, url, headers=headers, stream=True, **kwargs
        )
        yield response
        ok = response.ok
    finally:
        if response is not None:
            response.close()
        record(
            url,
            mode,
            method,
            response.status_code if response is not None else 0,
            response.raw.tell() if response is not None else 0,
            ok,
            headers.get("Range"),
        )


def _parallel(url, target):
    with (
        SLOTS,
        _request(
            url,
            "HEAD",
            "range",
            {"Accept-Encoding": "identity"},
            timeout=(3, 5),
            allow_redirects=False,
        ) as response,
    ):
        tag = response.headers.get("ETag", "")
        size = int(response.headers.get("Content-Length", "0"))
        if (
            response.status_code != 200
            or not ETAG.fullmatch(tag)
            or response.headers.get("Content-Encoding", "identity").lower()
            != "identity"
            or not MIN_SIZE <= size <= MAX_SIZE
        ):
            raise RangeUnavailable(
                "Archive metadata does not allow a stable ranged download"
            )

    stop = threading.Event()
    deadline = time.monotonic() + 35
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        staging = Path(work) / "archive"

        def fetch(part):
            start, end = size * part // PARTS, size * (part + 1) // PARTS - 1
            headers = {
                "Range": f"bytes={start}-{end}",
                "If-Match": tag,
                "Accept-Encoding": "identity",
            }
            try:
                with SLOTS:
                    if stop.is_set() or time.monotonic() >= deadline:
                        raise RangeUnavailable("Parallel archive transfer cancelled")
                    with _request(
                        url,
                        "GET",
                        "range",
                        headers,
                        timeout=(4, 8),
                        allow_redirects=False,
                    ) as response:
                        if (
                            response.status_code != 206
                            or response.headers.get("ETag") != tag
                            or response.headers.get("Content-Range")
                            != f"bytes {start}-{end}/{size}"
                            or response.headers.get("Content-Length")
                            != str(end - start + 1)
                            or response.headers.get(
                                "Content-Encoding", "identity"
                            ).lower()
                            != "identity"
                        ):
                            raise RangeUnavailable("Archive range or version differs")
                        with staging.open("r+b") as out:
                            out.seek(start)
                            received = 0
                            for block in response.iter_content(CHUNK):
                                if stop.is_set() or time.monotonic() >= deadline:
                                    raise RangeUnavailable(
                                        "Parallel archive transfer cancelled"
                                    )
                                received += len(block)
                                if received > end - start + 1:
                                    raise RangeUnavailable(
                                        "Archive range exceeds its span"
                                    )
                                out.write(block)
                            if received != end - start + 1:
                                raise RangeUnavailable("Incomplete archive range")
            except Exception:
                stop.set()
                raise

        with staging.open("wb") as out:
            out.truncate(size)
        with ThreadPoolExecutor(max_workers=PARTS) as pool:
            list(pool.map(fetch, range(PARTS)))
        staging.replace(target)


def fetch_archive(url, destination, replace_file):
    """Reuse the shared source cache and atomically publish only a complete archive."""
    cached = sources.cache_path(url)
    use_parallel = (
        official(url) and os.environ.get("KOWR_NMT_ARCHIVE_TRANSFER") != "serial"
    )
    mode = "full"
    if use_parallel and not cached.is_file():
        try:
            _parallel(url, cached)
        except (ValueError, requests.RequestException):
            mode = "fallback"
    if cached.is_file():
        with cached.open("rb") as source:
            replace_file(destination, lambda target: shutil.copyfileobj(source, target))
        return

    content = sources.cached_get(
        url, binary=True, timeout=300, **transport_options(mode)
    )
    replace_file(destination, lambda out: out.write(content))


def transport_options(mode):
    if not os.environ.get("KOWR_NMT_TRANSFER_LEDGER"):
        return {}

    def measured_get(url, **kwargs):
        with _request(url, "GET", mode, {}, **kwargs) as response:
            _ = response.content
            return response

    return {"transport": measured_get}
