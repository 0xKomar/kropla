"""Farm economics and irrigation: the drought bucket's irrigation rule, money arithmetic, lane layout."""
import numpy as np
import pandas as pd
from shapely.geometry import Polygon

from dzialki import drought as dr, economics as ec, irrigation_layout as il
from tests.test_drought import _parcels, _weather


def test_irrigation_removes_most_of_the_deficit_and_counts_water():
    w = _weather()
    base = dr.actual_deficit(_parcels(), w, [2010, 2011])
    irr = dr.actual_deficit(_parcels(), w, [2010, 2011], {"irrigation": {"dose_mm": 25, "min_interval_d": 3}})
    assert (irr["deficit"] <= base["deficit"] + 1e-9).all()
    assert irr["deficit"].sum() < 0.5 * base["deficit"].sum()
    assert (irr["irr"] > 0).any() and (base["irr"] == 0).all()
    assert (irr["irr"] <= irr["irr_events"] * 25 + 1e-9).all()       # never more than one dose per event


def test_leaving_room_for_rain_uses_less_water():
    w = _weather()
    full = dr.actual_deficit(_parcels(), w, [2010, 2011], {"irrigation": {"dose_mm": 25}})
    room = dr.actual_deficit(_parcels(), w, [2010, 2011], {"irrigation": {"dose_mm": 25, "refill_frac": 0.5}})
    # each pass refills less (room for rain): the mean net dose per event is smaller
    assert room["irr"].sum() / room["irr_events"].sum() < full["irr"].sum() / full["irr_events"].sum()


def test_margin_and_potential_yield():
    c = ec.CROPS["wheat"]
    m = ec.margin(np.array([60.0]), "wheat", 80.0)[0]
    assert np.isclose(m, 60 * (80 - c["per_dt_zl"]) - c["direct_zl_ha"] + ec.A0.subsidy_zl_ha)
    ym = ec.potential_yield("wheat", 60, 0.2, 0.5)
    assert np.isclose(ec.yields(np.array([0.2]), ym, 0.5)[0], 60)     # typical deficit gives the typical yield


def test_ky_range_is_ordered_and_capped_by_fao():
    lo, mid, hi = ec.ky_range("potatoes", {"potatoes": {"ky": 0.5}})
    assert lo == 0.5 and hi == dr.CROPS["potato"]["ky"] and lo < mid < hi


def test_investment_evaluation():
    years = [2020, 2021, 2022, 2023]
    base = ec.Case("base", years, [50] * 4, [1000, 1000, 1000, 1000])
    opt = ec.Case("opt", years, [60] * 4, [2000, 1500, 3000, 1000], extra_cost_zl=[100] * 4)
    ev = ec.evaluate_investment(base, opt, capex_zl_ha=5000, annuity_zl_ha=500, maintenance_zl_ha=50)
    assert ev["mean_gain_before_capital_zl_ha"] == round(np.mean([900, 400, 1900, -100]))
    assert ev["worst_year"]["year"] == 2023 and ev["best_year"]["year"] == 2022
    assert ev["payback_years"] == round(5000 / (775 - 50), 1)
    assert ev["npv_p10_zl_ha"] < ev["npv_zl_ha"] < ev["npv_p90_zl_ha"]


def test_irrigation_cost_physics():
    k = ec.irrigation_costs(ec.irrigation_capacity_ha())
    assert k["machines"] == 1
    assert 0.3 < k["energy_kwh_m3"] < 0.6                              # 90 m head, 55 % pump
    assert 10 < ec.irrigation_capacity_ha() < 15                       # 40 m3/h reel at peak demand
    assert ec.voivodeship_unit("30") == "023000000000" and ec.voivodeship_unit("14") == "071400000000"


def test_lane_layout_beats_rule_of_thumb_on_a_wide_field():
    g = Polygon([(0, 0), (420, 40), (400, 260), (-20, 230)])
    r = il.plan(g, il.Machine(), 25.0, wind_ms=2.5, wind_to_deg=45, n_offsets=3)
    b, n = r["best"].metrics, r["naive"].metrics
    assert b["useful_share_%"] >= n["useful_share_%"]
    assert all(run.length <= il.Machine().hose_m + 1e-6 for run in r["best"].runs)
    assert r["schedule"]["m3_per_pass"] > 0


def test_kernel_conserves_flow_and_spacing_table():
    k, _ = il.kernel(il.Machine(flow_m3h=40), 3.0, 0.0, 90.0)
    assert np.isclose(k.sum() * il.CELL ** 2, 40 * 1000)
    assert il.nrcs_spacing(0.2) == 0.65 and il.nrcs_spacing(3.0) == 0.50
    assert il.intake_rate("gl", 0.10) < il.intake_rate("gl", 0.0)


def test_mulch_and_deeper_roots_reduce_the_deficit():
    w, P = _weather(), _parcels()
    base = dr.actual_deficit(P, w, [2010, 2011])["deficit"].sum()
    assert dr.actual_deficit(P, w, [2010, 2011], {"evap_cut": 0.15})["deficit"].sum() < base
    assert dr.actual_deficit(P, w, [2010, 2011], {"root_add_cm": 20})["deficit"].sum() < base


def test_shifted_calendar_and_soil_complex():
    import farm_options as fo
    c = fo.shifted("maize", -10)
    assert c["nodes"][0] == (4, 21) and dr.CROPS["maize"]["nodes"][0] == (5, 1)
    assert fo.complex_no("2") == 2 and fo.complex_no("2z") is None and fo.complex_no(None) is None


def test_spin_up_year_is_not_counted_in_the_first_season():
    w = _weather()                                              # 2009-2011, first year = spin-up
    one = dr.actual_deficit(_parcels(), w, [2010, 2011])
    alone = dr.actual_deficit(_parcels(), w.loc["2010":], [2010, 2011])
    etc_2010 = (w.loc["2010"].et0.sum())
    assert (one["etc"][:, 0] <= etc_2010 * 1.3).all()          # not 2009 + 2010
    assert np.allclose(one["rain"][:, 0], alone["rain"][:, 0])


def test_gap_filled_weather_is_detected_and_its_season_dropped():
    idx = pd.date_range("2020-01-01", "2021-12-31")
    rng = np.random.default_rng(1)
    w = pd.DataFrame({"tmax": rng.normal(15, 5, len(idx)), "tmin": rng.normal(5, 4, len(idx)),
                      "precip": rng.gamma(0.5, 3, len(idx))}, index=idx)
    w.loc["2021-05-01":, ["tmax", "tmin", "precip"]] = [22.2, 10.0, 0.7]     # tail filled with last value
    f = dr.filled_days(w)
    assert f.loc["2021-06"].all() and not f.loc["2020"].any()
    assert dr.usable_years(w, [2020, 2021]) == [2020]


def test_irrigation_stops_before_harvest():
    w = _weather()
    full = dr.actual_deficit(_parcels(), w, [2010, 2011], {"irrigation": {"dose_mm": 25}})
    stop = dr.actual_deficit(_parcels(), w, [2010, 2011], {"irrigation": {"dose_mm": 25, "stop_before_end_d": 30}})
    assert stop["irr"].sum() < full["irr"].sum()


def test_prudent_price_is_capped_by_latest_and_real_median():
    s = {y: 40.0 for y in range(2015, 2023)} | {2023: 95.0, 2024: 95.0, 2025: 60.0}
    r = ec.real_prices(s)
    assert r[2025] == 60.0 and r[2015] > 40.0                 # older prices in today's money
    import unittest.mock as um
    with um.patch.object(ec, "price_series", return_value=s):
        p = ec.price_now("potatoes", None)
    assert p["zl_dt"] == min(60.0, p["real_median_zl_dt"]) and p["low"] < p["high"]


def test_parcel_yield_levels_follow_gus_and_options_use_the_variant_response():
    xb = np.array([0.2, 0.4])
    y0 = ec.parcel_yields(xb, xb, typical=300, x_region=0.2, k_level=0.5, ky=1.1)
    assert np.isclose(y0[0], 300) and y0[1] < 300               # regional deficit -> regional yield
    y_irr = ec.parcel_yields(xb, np.zeros(2), 300, 0.2, 0.5, 1.1)
    ym = 300 / (1 - 1.1 * 0.2)                                   # Ym of the variant's response
    assert (y_irr <= ym + 1e-9).all() and np.isclose(y_irr[0] - y0[0], ym * 1.1 * 0.2)
    lo = ec.parcel_yields(xb, np.zeros(2), 300, 0.2, 0.5, 0.5)
    assert (y_irr - y0 > lo - y0).all()                          # steeper response -> bigger gain
