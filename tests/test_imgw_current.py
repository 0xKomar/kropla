from datetime import date
from unittest.mock import patch

import pandas as pd

from dzialki import imgw


def test_current_prepared_partition_expires_after_its_source_check(
    tmp_path, monkeypatch
):
    today = date.today()
    path = imgw.prepared_path(tmp_path, "daily", 295, today.year)
    data = pd.DataFrame(
        {key: [1.0] for key in ("tmin", "tmax", "tmean", "precip", "sun_h")},
        index=pd.DatetimeIndex([f"{today.year}-01-01"]),
    )
    monkeypatch.setenv(imgw.PREPARED_ENV, str(tmp_path))

    imgw.write_prepared(path, "daily", data)
    assert imgw._prepared("daily", 295, today.year) is None

    imgw.write_prepared(path, "daily", data, checked_on=today)
    with patch(
        "dzialki.imgw._station_year",
        side_effect=AssertionError("local partition expected"),
    ):
        result = imgw.station_daily(295, today.year, today)
    pd.testing.assert_frame_equal(result, data, check_index_type=False)


def test_confirmed_closed_archive_absence_tries_backup_station(tmp_path, monkeypatch):
    from prepare_imgw import verify_missing

    day = date(2024, 7, 21)
    frame = pd.DataFrame(
        {"tmax": [26.0], "tmin": [14.0], "tmean": [20.0], "precip": [3.0], "sun_h": [6.0]},
        index=pd.DatetimeIndex([day]),
    )
    imgw.write_prepared(imgw.prepared_path(tmp_path, "daily", 230, day.year), "daily", frame)
    records = [{"kind": "daily", "station": 210, "year": day.year, "status": "source_unavailable"}]
    monkeypatch.setenv(imgw.PREPARED_ENV, str(tmp_path))
    monkeypatch.setattr(imgw, "nearest", lambda *args: [(210, 5.0), (230, 15.0)])
    with patch("prepare_imgw.requests.get") as get:
        response = get.return_value.__enter__.return_value
        response.text = '<a href="2024_230_s.zip">station</a><a href="2024_07_s.zip">month</a>'
        verify_missing(tmp_path, records)
        assert not imgw.known_archive_absent("daily", 210, day.year)
        response.text = '<a href="2024_230_s.zip">station</a>'
        verify_missing(tmp_path, records)
        assert records[0]["status"] == "source_absent"

    with patch("dzialki.imgw._get", side_effect=AssertionError("no archive probes expected")):
        result, used = imgw.weighted_daily(50., 20., [day.year], day, n=1)
    assert result.at[pd.Timestamp(day), "precip"] == 3.0
    assert [row["code"] for row in used] == [230]


def test_slow_imgw_host_budget_bounds_month_and_station_attempts(tmp_path, monkeypatch):
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    attempted = []

    class SlowArchive(BaseHTTPRequestHandler):
        def do_GET(self):
            attempted.append(self.path)
            if self.path.endswith("_210_s.zip"):
                self.send_error(404)
            else:
                time.sleep(1)

    day = date(2024, 7, 21)
    frame = pd.DataFrame(
        {"tmax": [26.0], "tmin": [14.0], "tmean": [20.0], "precip": [3.0], "sun_h": [6.0]},
        index=pd.DatetimeIndex([day]),
    )
    imgw.write_prepared(imgw.prepared_path(tmp_path, "daily", 230, day.year), "daily", frame)
    monkeypatch.setenv(imgw.PREPARED_ENV, str(tmp_path))
    monkeypatch.setattr(imgw, "nearest", lambda *args: [(210, 5.), (230, 15.)])
    monkeypatch.setattr(imgw.sources, "CACHE", tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), SlowArchive) as server:
        monkeypatch.setattr(imgw, "DAILY", f"http://127.0.0.1:{server.server_port}/")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            started = time.monotonic()
            with imgw.archive_budget(0.7):
                result, used = imgw.weighted_daily(50., 20., [day.year], day, n=1)
            assert time.monotonic() - started < 1.5
        finally:
            server.shutdown()
            worker.join()
    assert attempted[0].endswith("_210_s.zip")
    assert 2 <= len(attempted) <= 4
    assert result.at[pd.Timestamp(day), "precip"] == 3.0
    assert [row["code"] for row in used] == [230]



def test_archive_budget_keeps_cached_bytes_accessible(tmp_path, monkeypatch):
    import hashlib

    monkeypatch.setattr(imgw.sources, "CACHE", tmp_path)
    url = imgw.station_archive_url("daily", 230, 2024)
    key = hashlib.sha1((url + "{}").encode()).hexdigest()
    (tmp_path / key).write_bytes(b"cached archive")

    with imgw.archive_budget(0), patch(
        "dzialki.sources.SESSION.get", side_effect=AssertionError("no network expected"),
    ):
        assert imgw._get(url) == b"cached archive"
        assert imgw._get(url + "/missing") is None


def test_report_build_rejects_missing_year_but_allows_individual_station_gaps():
    from prepare_imgw import report_build_status

    years = {"daily": [2024, 2025], "hourly": [2025]}
    records = [
        {"kind": "daily", "year": 2024, "status": "prepared"},
        {"kind": "daily", "year": 2024, "status": "source_absent"},
        {"kind": "hourly", "year": 2025, "status": "prepared"},
    ]
    assert report_build_status(records, years) == 1
    records.append({"kind": "daily", "year": 2025, "status": "prepared"})
    assert report_build_status(records, years) == 0


def test_current_months_are_shared_across_stations_only_within_one_report(monkeypatch):
    from collections import Counter

    day = date.today().replace(month=2, day=15)
    codes = [210, 230, 250]
    calls = Counter()
    monkeypatch.setattr(imgw, "nearest", lambda *args: list(zip(codes, (10., 20., 30.))))
    monkeypatch.setattr(imgw, "_prepared", lambda *_: None)
    monkeypatch.setattr(imgw, "_station_year", lambda *_: None)

    def monthly(year, month):
        calls[month] += 1
        if month == 2:
            return None
        return pd.DataFrame(
            {"code": codes, "precip": [2., 3., 4.]},
            index=pd.DatetimeIndex([date(year, month, 1)] * 3),
        )

    monkeypatch.setattr(imgw, "_month_all", monthly)
    for report_number in (1, 2):
        observations, stations = imgw.weighted_daily(50., 20., [day.year], day)
        assert [station["code"] for station in stations] == codes
        assert observations.precip.iloc[0] == (
            (2 / 100 + 3 / 400 + 4 / 900) / (1 / 100 + 1 / 400 + 1 / 900)
        )
        # Confirmed observations are reused; a transient miss allows another station to retry.
        assert calls == {1: report_number, 2: 3 * report_number}
