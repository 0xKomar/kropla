from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import pandas as pd

from dzialki import imgw, waterhistory


class WeatherEvidenceTests(TestCase):
    def test_closed_prepared_series_uses_local_values_only_through_requested_day(self):
        with TemporaryDirectory() as root, patch.dict("os.environ", {imgw.PREPARED_ENV: root}):
            dates = pd.DatetimeIndex(["2024-06-15", "2024-06-16", "2024-06-17"], name="date")
            measurements = pd.DataFrame(
                {"tmin": 11, "tmax": 24, "tmean": 17, "precip": [0., np.nan, 21.], "sun_h": 7},
                index=dates,
            )
            partition = imgw.prepared_path(Path(root), "daily", 295, 2024)
            imgw.write_prepared(partition, "daily", measurements)
            with patch("dzialki.imgw._station_year") as read_archive:
                result = imgw.station_daily(295, 2024, date(2024, 6, 16))
            read_archive.assert_not_called()

        self.assertEqual(result.index.to_list(), dates[:2].to_list())
        self.assertEqual(result.precip.iloc[0], 0)
        self.assertTrue(pd.isna(result.precip.iloc[1]))

    def test_daily_coverage_keeps_near_station_and_reads_only_needed_backups(self):
        day = date(2024, 6, 12)
        archive = pd.DataFrame({"precip": [3.]}, index=pd.DatetimeIndex([day]))
        nearby = [(295, 10), (280, 20), (385, 30), (270, 40), (272, 50)]
        with (
            patch("dzialki.imgw.nearest", return_value=nearby),
            patch("dzialki.imgw.station_daily", side_effect=lambda code, *_: None if code == 280 else archive)
            as read_station,
        ):
            result, used = imgw.weighted_daily(50., 20., [2024], day)
        self.assertEqual([station["code"] for station in used], [295, 385, 270])
        self.assertEqual({call.args[0] for call in read_station.call_args_list}, {295, 280, 385, 270})
        self.assertAlmostEqual(result.precip.iloc[0], 3.)

    def test_imgw_distinguishes_explicit_no_rain_and_missing_measurement(self):
        source = pd.DataFrame(np.nan, index=range(4), columns=range(21))
        source[2], source[3], source[4] = [2024] * 4, [6] * 4, [1, 2, 3, 4]
        source[13] = [np.nan, 0.0, 8.4, -999.0]
        source[14] = [9, 8, 0, np.nan]

        rain = imgw._parse_main(source).precip

        self.assertEqual(rain.iloc[0], 0.0)
        self.assertTrue(pd.isna(rain.iloc[1]))
        self.assertEqual(rain.iloc[2], 8.4)
        self.assertTrue(pd.isna(rain.iloc[3]))

    def test_historical_weather_never_includes_after_requested_day(self):
        idx = pd.to_datetime(["2024-06-15", "2024-06-16", "2024-06-17"])
        frame = pd.DataFrame({"precip": [1.0, 2.0, 30.0]}, index=idx)
        analysis = date(2024, 6, 16)
        with patch("dzialki.imgw._station_year", return_value=frame):
            data = imgw.station_daily(566, 2024, analysis)
            missing = imgw.station_daily(566, 2024, date(2024, 6, 14))

        self.assertIsNone(missing)
        self.assertEqual(data.precip.to_list(), [1.0, 2.0])
        self.assertEqual(imgw.recent_full_years(3, today=analysis), [2021, 2022, 2023])

    @staticmethod
    def frame():
        idx = pd.date_range("2022-11-01", "2024-08-01")
        return pd.DataFrame({"precip": 1.0}, index=idx)

    @staticmethod
    def mocked_history(frame, analysis, crop="winter_wheat", awc_mm=120.0):
        def daily_et0(weather, lat, altitude):
            if weather.index[-1].date() > analysis:
                raise AssertionError("future weather reached ET0")
            return pd.Series(3.0, index=weather.index), pd.Series(True, index=weather.index)

        with (
            patch(
                "dzialki.waterhistory.imgw.weighted_daily",
                return_value=(frame, [{"altitude_m": 100}]),
            ),
            patch("dzialki.waterhistory.daily_et0", side_effect=daily_et0),
        ):
            return waterhistory.history(50.0, 20.0, crop, analysis, awc_mm=awc_mm, n=2)

    def test_deferred_soil_evidence_produces_the_same_water_assessment(self):
        frame, analysis = self.frame(), date(2024, 6, 20)
        numeric = self.mocked_history(frame, analysis)
        deferred = self.mocked_history(frame, analysis, awc_mm=lambda: 120.0)
        numeric.pop("imgw_daily_s")
        deferred.pop("imgw_daily_s")
        self.assertEqual(numeric, deferred)

    def test_missing_rainfall_or_entire_day_omits_season_without_hiding_other_years(self):
        for mode in ("missing value", "missing date"):
            with self.subTest(mode=mode):
                frame = self.frame()
                if mode == "missing value":
                    frame.loc["2024-05-08", "precip"] = np.nan
                else:
                    frame = frame.drop(pd.Timestamp("2024-05-08"))
                report = self.mocked_history(frame, date(2024, 6, 20))
                self.assertEqual(report["omitted_season_years"], [2024])
                self.assertEqual([s["year"] for s in report["seasons"]], [2023])
                self.assertIsNone(report["current"])

    def test_real_zero_rain_is_accepted_and_date_and_crop_affect_results(self):
        frame = self.frame()
        frame.loc["2024-05-08", "precip"] = 0.0
        early = self.mocked_history(frame, date(2024, 6, 15))
        later = self.mocked_history(frame, date(2024, 6, 20))
        maize = self.mocked_history(frame, date(2024, 6, 20), "maize")

        self.assertEqual(early["omitted_season_years"], [])
        self.assertTrue(early["seasons"][-1]["partial"])
        self.assertEqual(early["seasons"][-1]["end"], "2024-06-15")
        self.assertEqual(later["seasons"][-1]["end"], "2024-06-20")
        self.assertEqual(later["seasons"][-1]["rain_mm"], early["seasons"][-1]["rain_mm"] + 5)
        self.assertNotEqual(maize["seasons"][-1]["etc_mm"], later["seasons"][-1]["etc_mm"])

    def test_report_requests_wind_for_years_before_the_historical_analysis(self):
        from threading import Event

        from shapely.geometry import box

        import parcel_report

        captured = []
        started = Event()

        def wind(lat, lon, years):
            captured.extend(years)
            started.set()
            return None, None, [], []

        info = {"id": "200702_2.0006.118", "geom": box(700800, 587200, 700900, 587300)}
        with (
            patch("parcel_report.parcel_info", return_value=info),
            patch("parcel_report.soil_info", return_value={"awc_mm": 120.0}),
            patch("parcel_report.bdot.prepare"),
            patch("parcel_report.waterhistory.history", return_value={}),
            patch("parcel_report.imgw.wind_rose", side_effect=wind),
            patch(
                "parcel_report.natura2000.check",
                return_value=parcel_report.natura2000.unchecked("test"),
            ),
            patch("parcel_terrain.analyze", side_effect=LookupError("terrain fixture only")),
        ):
            status, _ = parcel_report.run(info["id"], date(2022, 6, 15), "maize", 150, 300)
            self.assertTrue(started.wait(1.0))

        self.assertEqual(status, 3)
        self.assertEqual(captured, [2019, 2020, 2021])

    def test_wind_reports_only_years_with_valid_observations(self):
        from io import BytesIO
        from zipfile import ZipFile

        def archive(speed):
            source = BytesIO()
            fields = ["0"] * 26
            fields[3], fields[23], fields[25] = "5", "270", str(speed)
            with ZipFile(source, "w") as zipped:
                zipped.writestr("s_t_fixture.csv", ",".join(fields))
            return source.getvalue()

        def cached(url):
            return archive(3.0 if "/2020/" in url else 0.0)

        with (
            patch("dzialki.imgw.nearest", return_value=[(566, 10.0)]),
            patch("dzialki.imgw._get", side_effect=cached),
        ):
            rose, speed, stations, years = imgw.wind_rose(50.0, 20.0, [2020, 2021])
            unavailable = imgw.wind_rose(50.0, 20.0, [2021])

        self.assertEqual((speed, stations, years), (3.0, ["Kraków-Balice"], [2020]))
        self.assertEqual(rose.power.idxmax(), 12)
        self.assertEqual(unavailable, (None, None, [], []))

    def test_evapotranspiration_keeps_absent_weather_missing(self):
        index = pd.date_range("2024-06-01", periods=10)
        frame = pd.DataFrame(
            {
                "tmax": 22.0, "tmin": 11.0, "tmean": 16.0, "sun_h": 8.0,
                "vp_kpa": np.nan, "wind10": np.nan,
            },
            index=index,
        )
        estimated, measured = waterhistory.daily_et0(frame, 50.0, 100.0)
        absent, _ = waterhistory.daily_et0(frame * np.nan, 50.0, 100.0)

        self.assertTrue(estimated.gt(0).all())
        self.assertFalse(measured.any())
        self.assertTrue(absent.isna().all())


class SharedModelTests(TestCase):
    def test_live_report_uses_the_drought_crop_table(self):
        from dzialki import drought as dr
        for crop, c in waterhistory.CROPS.items():
            g = dr.CROPS[c["group"]]
            self.assertEqual(list(c["kc"]), list(g["kc"]), crop)
            self.assertEqual([tuple(x) for x in c["stages"]], [tuple(x) for x in g["nodes"]], crop)
            self.assertAlmostEqual(c["zr"] * 100, g["root_cm"])
        self.assertEqual(waterhistory.KC_OFF, dr.OFFSEASON_KC)

    def test_texture_profile_gives_the_drought_soil_capacity_with_a_band(self):
        from dzialki import drought as dr
        loess = [("pł", 0, 250)]
        cap = waterhistory.root_zone_capacity("winter_wheat", 110.0, loess, "soil_map_texture")
        self.assertAlmostEqual(cap["taw_mm"], dr.taw_mm(loess, 150))
        self.assertLess(cap["taw_low_mm"], cap["taw_mm"])
        self.assertLess(cap["taw_mm"], cap["taw_high_mm"])
        # measured Polish loess (Bogdał et al. 2016): ~384 mm in 0-150 cm lies inside the band
        self.assertLessEqual(cap["taw_low_mm"], 384)
        self.assertGreaterEqual(cap["taw_high_mm"], 384)
        lookup = waterhistory.root_zone_capacity("winter_wheat", 110.0, None, "soil_map_complex")
        self.assertAlmostEqual(lookup["taw_mm"], 165.0)
        self.assertEqual(lookup["source"], "soil_map_complex")

    def test_season_deficit_range_brackets_the_central_value(self):
        frame = WeatherEvidenceTests.frame()
        frame["precip"] = 0.5
        rep = WeatherEvidenceTests.mocked_history(frame, date(2024, 8, 1))
        self.assertTrue(rep["seasons"])
        for s in rep["seasons"]:
            lo, hi = s["crop_deficit_range_mm"]
            self.assertLessEqual(lo, s["crop_deficit_mm"] + 1e-6)
            self.assertGreaterEqual(hi, s["crop_deficit_mm"] - 1e-6)
        self.assertEqual(len(rep["taw_range_mm"]), 2)
        for s in rep["seasons"]:
            lo, hi = s["initial_condition_range_mm"]
            self.assertLessEqual(lo, s["crop_deficit_mm"] + 1e-6)
            self.assertGreaterEqual(hi, s["crop_deficit_mm"] - 1e-6)


class ContinuousRunTests(TestCase):
    def test_initial_condition_matters_less_after_the_first_season(self):
        idx = pd.date_range("2021-01-01", "2024-08-01")
        frame = pd.DataFrame({"precip": np.where(idx.month.isin([5, 6, 7]), 0.3, 1.5)}, index=idx)
        rep = WeatherEvidenceTests.mocked_history(frame, date(2024, 8, 1))
        spreads = [abs(s["initial_condition_range_mm"][1] - s["initial_condition_range_mm"][0])
                   for s in rep["seasons"]]
        self.assertEqual(len(spreads), 2)
        self.assertLessEqual(spreads[-1], spreads[0] + 1e-6)
        self.assertIn("continuous", rep["water_balance"])
