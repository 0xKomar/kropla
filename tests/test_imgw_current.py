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
