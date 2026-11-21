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
    assert room["irr"].sum() < full["irr"].sum()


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
