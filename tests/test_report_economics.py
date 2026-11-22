from datetime import date
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from dzialki import report_economics as re_, waterhistory

MARKET = {"as_of": "2026-11-22", "crops": {
    "wheat": {"national": {"price_zl_dt": 82.0, "price_low_zl_dt": 66.0, "price_high_zl_dt": 99.0,
                           "price_years": "2023-2025", "typical_yield_dt_ha": 55.0}, "by_voivodeship": {}},
    "potatoes": {"national": None, "by_voivodeship": {"26": {
        "price_zl_dt": 95.0, "price_low_zl_dt": 60.0, "price_high_zl_dt": 120.0, "price_years": "2023-2025",
        "typical_yield_dt_ha": 300.0}}},
}}


def history(crop="winter_wheat", awc_mm=120.0, analysis=date(2024, 10, 31)):
    idx = pd.date_range("2021-11-01", analysis)
    frame = pd.DataFrame({"precip": 1.0}, index=idx)
    with (
        patch("dzialki.waterhistory.imgw.weighted_daily", return_value=(frame, [{"altitude_m": 100}])),
        patch("dzialki.waterhistory.daily_et0",
              side_effect=lambda w, lat, alt: (pd.Series(3.5, index=w.index), pd.Series(True, index=w.index))),
    ):
        return waterhistory.history(50.0, 20.0, crop, analysis, awc_mm=awc_mm, n=3)


def runs(xs, deficit=None):
    return {str(y): {"x": x, "deficit_mm": (deficit or [100 * v for v in xs])[i]}
            for i, (y, x) in enumerate(zip((2021, 2022, 2023, 2024), xs))}


class WaterScenarioTests(TestCase):
    def test_what_if_runs_cover_whole_seasons_and_move_the_deficit_the_right_way(self):
        h = history("potato")
        sc = h["scenarios"]
        base = sc["crops"]["potato"]
        self.assertEqual(sorted(base), ["2022", "2023", "2024"])
        self.assertEqual(set(sc["crops"]), set(waterhistory.CROPS))
        for y, row in base.items():
            self.assertLessEqual(sc["organic_matter"][y]["deficit_mm"], row["deficit_mm"])
            self.assertLessEqual(sc["shelter"][y]["deficit_mm"], row["deficit_mm"])
            self.assertLess(sc["irrigation"][y]["x"], row["x"])
            self.assertGreater(sc["irrigation"][y]["irrigation_mm"], 0)
            self.assertLessEqual(sc["reference_soil"]["potato"][y]["deficit_mm"], row["deficit_mm"])

    def test_what_if_runs_use_only_whole_seasons_of_the_chosen_crop(self):
        h = history("maize", analysis=date(2024, 8, 15))
        # the 2024 maize season is cut at the analysis date: no crop is compared on it
        for crop_runs in h["scenarios"]["crops"].values():
            self.assertEqual(sorted(crop_runs), ["2022", "2023"])


class EconomicsTests(TestCase):
    def scenarios(self):
        x = [0.10, 0.30, 0.05, 0.25]
        return {
            "crops": {"potato": runs(x), "winter_wheat": runs([v / 2 for v in x]), "grassland": runs(x)},
            "reference_soil": {"potato": runs([v * 0.8 for v in x]), "winter_wheat": runs([v / 3 for v in x])},
            "organic_matter": runs([v * 0.9 for v in x]),
            "shelter": runs([v * 0.95 for v in x]),
            "irrigation": {y: {**r, "x": 0.0, "irrigation_mm": 100 * r["x"]} for y, r in runs(x).items()},
        }

    def evaluate(self, **kw):
        water = {"status": "available", "scenarios": self.scenarios()}
        return re_.evaluate(water, kw.get("crop", "potato"), "260305_5.0007.784", 2.0, market=MARKET,
                            response={"potatoes": {"ky": 0.52, "x_mean": 0.15}, "wheat": {"ky": 0.64, "x_mean": 0.12}})

    def test_money_per_season_follows_the_deficit(self):
        e = self.evaluate()
        self.assertEqual(e["status"], "available")
        self.assertEqual(e["price_zl_dt"], 95.0)          # regional price, national missing
        by_year = {s["year"]: s for s in e["seasons"]}
        self.assertEqual(e["worst_year"], 2022)
        self.assertLess(by_year[2022]["yield_dt_ha"], by_year[2023]["yield_dt_ha"])
        self.assertEqual(e["loss_years"], sum(s["loss_pct"] > 20 for s in e["seasons"]))

    def test_options_report_ranges_and_cheaper_water_measures_pay(self):
        e = self.evaluate()
        m = {o["id"]: o for o in e["measures"]}
        self.assertEqual(set(m), {"organic_matter", "shelterbelt", "irrigation"})
        for o in m.values():
            self.assertLessEqual(o["gain_low_zl_ha_year"], o["gain_zl_ha_year"])
            self.assertLessEqual(o["gain_zl_ha_year"], o["gain_high_zl_ha_year"])
        self.assertGreater(m["organic_matter"]["gain_zl_ha_year"], 0)
        self.assertEqual(m["organic_matter"]["verdict"], "pays")
        self.assertGreater(m["irrigation"]["capex_zl_ha"], 0)

    def test_cause_split_adds_up_and_crop_options_skip_unpriced_crops(self):
        e = self.evaluate()
        c = e["causes"]
        self.assertAlmostEqual(c["weather_mm"] + c["soil_mm"] + c["crop_mm"], c["deficit_mm"], delta=0.2)
        self.assertEqual([o["crop"] for o in e["crop_options"] if o["current"]], ["potato"])
        self.assertNotIn("grassland", [o["crop"] for o in e["crop_options"]])

    def test_grassland_and_missing_history_are_reported_not_guessed(self):
        self.assertEqual(self.evaluate(crop="grassland")["status"], "unavailable")
        self.assertEqual(re_.evaluate({"status": "unavailable"}, "potato", "26", 1.0)["status"], "unavailable")


class RangeTests(TestCase):
    def test_price_range_always_contains_the_prudent_price(self):
        m = re_.market_for("wheat", "30", {"crops": {"wheat": {"national": {
            "price_zl_dt": 60.0, "price_low_zl_dt": 70.0, "price_high_zl_dt": 90.0, "typical_yield_dt_ha": 50}}}})
        self.assertEqual((m["price_low_zl_dt"], m["price_high_zl_dt"]), (60.0, 90.0))

    def test_ranges_contain_the_central_value_and_widen_with_the_soil_band(self):
        t = EconomicsTests()
        water = {"status": "available", "scenarios": t.scenarios()}
        resp = {"potatoes": {"ky": 0.52, "x_mean": 0.15}, "wheat": {"ky": 0.64, "x_mean": 0.12}}
        narrow = re_.evaluate(water, "potato", "260305_5.0007.784", 2.0, market=MARKET, response=resp)
        sc = t.scenarios()
        scale = lambda r, f: {y: {**v, "x": min(1.0, v["x"] * f)} for y, v in r.items()}
        sc["band"] = {b: {"crop": scale(sc["crops"]["potato"], f), "organic_matter": scale(sc["organic_matter"], f),
                          "shelter": scale(sc["shelter"], f), "irrigation": sc["irrigation"]}
                      for b, f in (("low", 1.4), ("high", 0.6))}
        wide = re_.evaluate({"status": "available", "scenarios": sc}, "potato", "260305_5.0007.784", 2.0,
                            market=MARKET, response=resp)
        for e in (narrow, wide):
            self.assertLessEqual(e["margin_zl_ha_low"], e["margin_zl_ha_mean"])
            self.assertGreaterEqual(e["margin_zl_ha_high"], e["margin_zl_ha_mean"])
            for mm in e["measures"]:
                self.assertLessEqual(mm["gain_low_zl_ha_year"], mm["gain_zl_ha_year"])
                self.assertGreaterEqual(mm["gain_high_zl_ha_year"], mm["gain_zl_ha_year"])
            for o in e["crop_options"]:
                self.assertLessEqual(o["margin_zl_ha_low"], o["margin_zl_ha_mean"])
                self.assertGreaterEqual(o["margin_zl_ha_high"], o["margin_zl_ha_mean"])
        self.assertLess(wide["margin_zl_ha_low"], narrow["margin_zl_ha_low"])
        self.assertGreater(wide["margin_zl_ha_high"], narrow["margin_zl_ha_high"])
