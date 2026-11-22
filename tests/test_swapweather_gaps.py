from unittest.mock import patch

import numpy as np
import pandas as pd

from dzialki import swapweather


def test_missing_rain_days_are_not_interpolated():
    idx = pd.date_range("2020-06-01", "2020-06-10")
    day = pd.DataFrame({"tmax": 25.0, "tmin": 12.0, "precip": [0, 0, 30.0, 0, 0, 0, 0, 0, 0, 20.0],
                        "snow_cm": 0.0, "sun_h": 8.0}, index=idx).drop(idx[4:8])   # 4 missing days
    with patch.object(swapweather, "imgw_daily_full", return_value=day):
        out = swapweather.weather_for_swap([(1, 1.0)], [2020], 52.0, measured=False)
    gap = out.loc["2020-06-05":"2020-06-08"]
    assert (gap.RAIN == 0).all()
    assert (gap.SRC_MET == "filled").all()
    assert np.isclose(gap.TMAX, 25.0).all()
