import hashlib
from contextlib import contextmanager

import httpx
import numpy as np
import pytest

from dzialki import nmt_cog, nmt_gzip, terrain


def test_gzip_source_reads_identical_window_and_rejects_damage(tmp_path, monkeypatch):
    source = tmp_path / "source.asc"
    source.write_bytes(
        b"ncols 3\nnrows 2\nxllcorner 10\nyllcorner 20\ncellsize 1\nNODATA_value -9999\n1.11 2.22 3.33\n4.44 -9999 6.66\n"
    )
    sheet = {
        "url_do_pobrania": "https://example.test/source.asc",
        "cog_grid": [10, 22, 3, 2],
    }
    sheet.update(nmt_gzip.pack_archive(sheet, source, tmp_path))
    packed = (tmp_path / nmt_gzip._name(sheet)).read_bytes()
    sent = []

    @contextmanager
    def stream(method, url, **kwargs):
        assert method == "GET"
        assert url == "https://example.test/release/" + nmt_gzip._name(sheet)
        response = httpx.Response(
            200, stream=httpx.ByteStream(packed), request=httpx.Request(method, url)
        )
        sent.append(len(packed))
        yield response

    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setenv("KOWR_NMT_TRANSFER", "gzip")
    target, window = nmt_cog._read_part(
        sheet, "https://example.test/release", (11, 20, 13, 22), (2, 2)
    )
    _, original = terrain._parse_ascii(source)
    assert target == (slice(0, 2), slice(0, 2))
    np.testing.assert_array_equal(window, original[:, 1:])
    assert sent == [sheet["gzip_bytes"]]
    sheet["archive_sha256"] = hashlib.sha256(b"incorrect").hexdigest()
    with pytest.raises(ValueError, match="integrity"):
        nmt_cog._read_part(
            sheet, "https://example.test/release", (11, 20, 13, 22), (2, 2)
        )


@pytest.mark.parametrize(
    "failure", [KeyError("gzip_bytes"), ValueError("checksum"), None]
)
def test_prepared_delivery_failure_uses_archive_except_in_strict_trials(
    monkeypatch, failure
):
    from dzialki import nmt_cog_catalog

    def prepared(*args, **kwargs):
        if failure:
            raise failure

    retrieved = []

    def native(area):
        retrieved.append(area)
        return []

    monkeypatch.setenv("KOWR_NMT_COG_BASE_URL", "https://example.test/fixture")
    monkeypatch.setenv("KOWR_NMT_TRANSFER", "gzip")
    monkeypatch.delenv("KOWR_NMT_COG_MANIFEST", raising=False)
    monkeypatch.delenv("KOWR_NMT_REQUIRE_TRANSFER", raising=False)
    monkeypatch.delenv("KOWR_NMT_REGION", raising=False)
    monkeypatch.setattr(nmt_cog_catalog, "load_window", prepared)
    monkeypatch.setattr(terrain, "find_sheets", native)
    area = (0, 0, 1, 1)
    with pytest.raises(terrain.NmtCoverageUnavailable):
        terrain.load_dem(area, buffer=0)
    assert retrieved == [area]
    monkeypatch.setenv("KOWR_NMT_REQUIRE_TRANSFER", "1")
    with pytest.raises(type(failure) if failure else nmt_cog.CogSourceError):
        terrain.load_dem(area, buffer=0)
    assert retrieved == [area]
