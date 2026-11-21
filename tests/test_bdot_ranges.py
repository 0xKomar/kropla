import io
import zipfile
from concurrent.futures import ThreadPoolExecutor

from dzialki import bdot, bdot_ranges


def test_selected_zip_reuses_original_members_without_downloading_other_layers(tmp_path, monkeypatch):
    contents = {
        "OT_BUBD_A.dbf": b"attributes",
        "OT_BUBD_A.shp": b"geometry",
        "OT_BUBD_A.shx": b"geometry index",
        "OT_UNUSED.shp": bytes(range(256)) * 900,
    }
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as complete:
        for name, value in contents.items():
            complete.writestr(name, value)
    source = data.getvalue()
    requests = []

    def get_range(_url, value, etag=None):
        requests.append((value, etag))
        a, b = value.removeprefix("bytes=").split("-")
        start, end = (int(a), int(b)) if a else (len(source) - int(b), len(source) - 1)
        return start, end, len(source), '"archive"', source[start:end + 1]

    monkeypatch.setattr(bdot_ranges, "_get_range", get_range)
    selected = tmp_path / "selected.zip"
    bdot_ranges.fetch_members("https://example.gov/archive.zip", selected, ("BUBD_A",))
    with zipfile.ZipFile(selected) as archive:
        for name, value in contents.items():
            if name.startswith("OT_BUBD_A"):
                assert archive.read(name) == value
    assert requests[0][0].startswith("bytes=-")
    assert len(requests) == 2 and requests[1][1] == '"archive"'
    assert int(requests[1][0].split("-")[1]) < 1024


def test_prepare_falls_back_to_one_complete_archive_for_concurrent_calls(tmp_path, monkeypatch):
    attempts = []
    monkeypatch.setattr(bdot, "RAW", tmp_path)

    def no_range(*_args):
        attempts.append("range")
        raise bdot_ranges.RangeUnavailable("server returned full content")

    def whole_zip(*_args, **_kwargs):
        attempts.append("full")
        return b"complete archive"

    monkeypatch.setattr(bdot.bdot_ranges, "fetch_members", no_range)
    monkeypatch.setattr(bdot.sources, "cached_get", whole_zip)
    with ThreadPoolExecutor(max_workers=2) as workers:
        paths = list(workers.map(bdot.prepare, ("2007", "2007")))
    assert paths == [tmp_path / "2007_SHP.zip"] * 2
    assert paths[0].read_bytes() == b"complete archive"
    assert attempts == ["range", "full"]
