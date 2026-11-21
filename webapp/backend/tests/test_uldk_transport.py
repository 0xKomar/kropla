import asyncio
import gzip
import time
from collections.abc import AsyncIterator

import httpx
import pytest

from kowr_api import uldk_transport

PARAMS = {"request": "GetParcelById", "result": "teryt,geom_wkt"}
PAYLOAD = b"0\n200702_2.0006.118|POLYGON ((22 53, 22 53.1, 22.1 53, 22 53))\n"


class Stream(httpx.AsyncByteStream):
    def __init__(self, parts: list[bytes], delay: float = 0.0) -> None:
        self.parts = parts
        self.delay = delay
        self.closed = False
        self.reads = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for part in self.parts:
            if self.delay:
                await asyncio.sleep(self.delay)
            self.reads += 1
            yield part

    async def aclose(self) -> None:
        self.closed = True


def setup(
    monkeypatch: pytest.MonkeyPatch,
    stream: Stream,
    headers: dict[str, str],
    *,
    status: int = 200,
) -> None:
    def response(request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept-Encoding"] == "identity"
        return httpx.Response(status, headers=headers, stream=stream)

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: client)


def test_small_and_compressed_complete_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    for headers, data in [({}, PAYLOAD), ({"content-encoding": "gzip"}, gzip.compress(PAYLOAD))]:
        stream = Stream([data[:10], data[10:]])
        setup(monkeypatch, stream, headers)
        assert uldk_transport.fetch(PARAMS) == PAYLOAD.decode()
        assert stream.closed
        monkeypatch.undo()


def test_legacy_unknown_length_closes_after_complete_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream = Stream([PAYLOAD[:20], PAYLOAD[20:], b"trailing response"])
    setup(monkeypatch, stream, {"content-length": "4294967295"})
    assert uldk_transport.fetch(PARAMS) == PAYLOAD.decode()
    assert stream.reads == 2
    assert stream.closed


def test_chunked_body_ignores_a_misleading_content_length(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = Stream([PAYLOAD])
    setup(
        monkeypatch,
        stream,
        {"transfer-encoding": "chunked", "content-length": "4294967296"},
    )
    assert uldk_transport.fetch(PARAMS) == PAYLOAD.decode()
    assert stream.closed


def test_official_outage_redirect_is_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = Stream([])
    setup(monkeypatch, stream, {"location": uldk_transport.OUTAGE_NOTICE}, status=302)
    with pytest.raises(uldk_transport.UldkError) as error:
        uldk_transport.fetch(PARAMS)
    assert error.value.status == 503 and stream.closed


@pytest.mark.parametrize("declared", ["4000000000", "invalid"])
def test_invalid_declared_length_is_refused_without_reading(
    monkeypatch: pytest.MonkeyPatch, declared: str
) -> None:
    stream = Stream([PAYLOAD])
    setup(monkeypatch, stream, {"content-length": declared})
    with pytest.raises(uldk_transport.UldkError) as error:
        uldk_transport.fetch(PARAMS)
    assert error.value.status == 502
    assert stream.reads == 0 and stream.closed


@pytest.mark.parametrize("encoding", ["identity", "gzip"])
def test_without_length_both_wire_and_decoded_bytes_have_a_limit(
    monkeypatch: pytest.MonkeyPatch, encoding: str
) -> None:
    monkeypatch.setattr(uldk_transport, "MAX_BYTES", 64)
    data = b"x" * 8192
    if encoding == "gzip":
        data = gzip.compress(data)
    stream = Stream([data])
    setup(monkeypatch, stream, {"content-encoding": encoding})
    with pytest.raises(uldk_transport.UldkError) as error:
        uldk_transport.fetch(PARAMS)
    assert error.value.status == 502
    assert stream.closed


def test_trickling_reply_cannot_extend_shared_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = Stream([b"x"] * 50, delay=0.005)
    setup(monkeypatch, stream, {})
    started = time.monotonic()
    with pytest.raises(uldk_transport.UldkError) as error:
        uldk_transport.fetch(PARAMS, deadline=started + 0.035)
    assert error.value.status == 504
    assert stream.reads < 50 and stream.closed


@pytest.mark.parametrize(("upstream", "status"), [(429, 503), (503, 503), (504, 504), (500, 502)])
def test_actionable_upstream_status(
    monkeypatch: pytest.MonkeyPatch, upstream: int, status: int
) -> None:
    stream = Stream([b"provider error"])
    setup(monkeypatch, stream, {}, status=upstream)
    with pytest.raises(uldk_transport.UldkError) as error:
        uldk_transport.fetch(PARAMS)
    assert error.value.status == status and stream.closed
