from unittest.mock import AsyncMock, patch

import httpx
import pytest
from shapely.geometry import box, mapping

from dzialki import nmt_coverage as coverage

URL = "https://opendata.geoportal.gov.pl/NumDaneWys/NMT/test.asc"
WINDOW = (0, 0, 100, 100)


def sheet(bounds, url=URL):
    return {
        "url_do_pobrania": url,
        "geometry": mapping(box(*bounds)),
        "char_przestrz": "1 m",
    }


def prefix(columns=100, rows=100, east=0, south=0):
    return (
        f"ncols {columns}\nnrows {rows}\nxllcorner {east}\nyllcorner {south}\n"
        "cellsize 1\nNODATA_value -9999\n1 2 3\n"
    ).encode()


def test_index_envelopes_only_trigger_an_exact_probe():
    with patch.object(coverage, "_headers", AsyncMock()) as headers:
        assert not coverage.archive_window_impossible(WINDOW, [sheet(WINDOW)])
        headers.assert_not_awaited()
    candidate = sheet((0, 0, 80, 100))
    with patch.object(coverage, "_headers", AsyncMock(return_value=[prefix(100)])):
        assert not coverage.archive_window_impossible(WINDOW, [candidate])
    with patch.object(coverage, "_headers", AsyncMock(return_value=[prefix(80)])):
        assert coverage.archive_window_impossible(WINDOW, [candidate])


def test_incomplete_headers_or_xyz_leave_full_validation():
    candidate = sheet((0, 0, 80, 100))
    with patch.object(coverage, "_headers", AsyncMock(return_value=[b"ncols 80\n"])):
        assert not coverage.archive_window_impossible(WINDOW, [candidate])
    with patch.object(coverage, "_headers", AsyncMock(return_value=None)):
        assert not coverage.archive_window_impossible(WINDOW, [candidate])
    with patch.object(coverage, "_headers", AsyncMock()) as headers:
        xyz = sheet((0, 0, 80, 100), URL.replace(".asc", ".xyz.zip"))
        assert not coverage.archive_window_impossible(WINDOW, [xyz])
        headers.assert_not_awaited()


def test_same_grid_alternates_count_towards_the_maximum_coverage():
    first = sheet((0, 0, 70, 100))
    alternate = sheet((70, 0, 90, 100), URL.replace("test", "other"))
    with patch.object(
        coverage, "_headers", AsyncMock(return_value=[prefix(70), prefix(30, east=70)])
    ):
        assert not coverage.archive_window_impossible(
            WINDOW, [{**first, "coverage_alternates": [alternate]}]
        )


def test_unbounded_http_200_is_rejected_before_consuming_body():
    import asyncio

    class UnexpectedBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            raise AssertionError("Unbounded body should never be read")
            yield

    async def scenario():
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, stream=UnexpectedBody())
        )
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(ValueError, match="bounded ASC prefix"):
                await coverage._header(client, URL)

    asyncio.run(scenario())
