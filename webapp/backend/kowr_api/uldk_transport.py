"""Bounded transport shared by the web lookup and the model worker."""

import asyncio
import time
import zlib
from collections.abc import Mapping

import httpx

URL = "https://uldk.gugik.gov.pl/"
EGIB_WFS_URL = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza"
LPIS_WFS_URL = "https://geoportal-w1.arimr.gov.pl/geoserver/lpis_public/dzialki_referencyjne/wfs"
OUTAGE_NOTICE = "https://integracja01.gugik.gov.pl/resp/uldk.php"
GUGIK_JUNK = b"0101000020E6100000000000000080564000000000008056400101"
TIMEOUT_S = 10.0
MAX_BYTES = 4 * 1024 * 1024
_UNKNOWN_LENGTH = 2**32 - 1

DETAILS = {
    502: (
        "GUGiK zwrócił nieprawidłowe dane działki. Spróbuj ponownie lub podaj pełny identyfikator."
    ),
    503: "Usługa działek GUGiK jest chwilowo niedostępna. Spróbuj ponownie za chwilę.",
    504: "GUGiK nie odpowiedział na czas. Spróbuj ponownie lub podaj pełny identyfikator.",
}


class UldkError(RuntimeError):
    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


def _complete_unknown_length(body: bytearray, fields: str) -> bool:
    """Recognize a complete newline-terminated ULDK reply before a legacy sentinel EOF."""
    if not body.endswith(b"\n"):
        return False
    first, _, rows = body.partition(b"\n")
    try:
        status = int(first.split()[0])
    except (IndexError, ValueError):
        return False
    if status < 0:
        return not rows.strip()
    records = rows.splitlines()
    columns = fields.split(",")
    if len(records) != max(status, 1):
        return False
    for record in records:
        parts = record.split(b"|")
        if len(parts) < len(columns):
            return False
        if "geom_wkt" in columns:
            geometry = parts[columns.index("geom_wkt")].strip()
            if not geometry.endswith(b")") or geometry.count(b"(") != geometry.count(b")"):
                return False
    return True


async def _request(params: Mapping[str, str], timeout: float, endpoint: str) -> str:
    headers = {"User-Agent": "kowr-api/0.1", "Accept-Encoding": "identity"}
    async with (
        asyncio.timeout(timeout),
        httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=min(4.0, timeout)),
            follow_redirects=False,
        ) as client,
        client.stream("GET", endpoint, params=params, headers=headers) as response,
    ):
        if (
            response.status_code == 302
            and endpoint == URL
            and response.headers.get("location") == OUTAGE_NOTICE
        ):
            raise UldkError("ULDK redirected to its service incident notice", 503)
        if response.status_code in {429, 503}:
            raise UldkError(f"provider HTTP {response.status_code}", 503)
        if response.status_code == 504:
            raise UldkError("provider HTTP 504", 504)
        response.raise_for_status()
        # HTTP chunked framing takes priority over any Content-Length header.
        chunked = response.headers.get("transfer-encoding", "").lower().endswith("chunked")
        length = None if chunked else response.headers.get("content-length")
        if length is not None and not length.isdecimal():
            raise UldkError("invalid Content-Length")
        declared = int(length) if length is not None else None
        sentinel = declared == _UNKNOWN_LENGTH
        if declared is not None and declared > MAX_BYTES and not sentinel:
            raise UldkError("declared response is too large")

        encoding = response.headers.get("content-encoding", "identity").lower().strip()
        if encoding not in {"identity", "gzip"}:
            raise UldkError("unsupported compressed response")
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" else None
        body = bytearray()
        received = 0
        async for chunk in response.aiter_raw():
            received += len(chunk)
            if received > MAX_BYTES:
                raise UldkError("wire response is too large")
            remaining = MAX_BYTES - len(body)
            decoded = decoder.decompress(chunk, remaining + 1) if decoder is not None else chunk
            if len(decoded) > remaining:
                raise UldkError("decoded response is too large")
            body.extend(decoded)
            if sentinel and (decoder is None or decoder.eof):
                if _complete_unknown_length(body, params.get("result", "")):
                    break
        if decoder is not None and (not decoder.eof or decoder.unused_data):
            raise UldkError("incomplete or concatenated gzip response")
        text = body.decode("utf-8")
        if "przekroczono limit" in text[:200].casefold():
            raise UldkError("provider quota exhausted", 503)
        return text


def fetch(params: Mapping[str, str], *, deadline: float | None = None, endpoint: str = URL) -> str:
    end = time.monotonic() + TIMEOUT_S if deadline is None else deadline
    try:
        for _ in range(3):
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise UldkError("lookup deadline exceeded", 504)
            text = asyncio.run(_request(params, remaining, endpoint))
            if endpoint != URL or GUGIK_JUNK not in text[:400].encode():
                return text
        raise UldkError("ULDK returned its junk geometry placeholder", 503)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise UldkError("lookup deadline exceeded", 504) from exc
    except httpx.ConnectError as exc:
        raise UldkError("provider connection failed", 503) from exc
    except (httpx.HTTPError, OSError, UnicodeError, ValueError, zlib.error) as exc:
        raise UldkError("invalid or incomplete provider response") from exc
