"""Drought cause decomposition: exactness and a fixed reference parcel (code review #2)."""
import numpy as np
import pandas as pd

from dzialki import drought as dr


def _weather():
    idx = pd.date_range("2009-01-01", "2011-12-31")
    rng = np.random.default_rng(0)
    doy = idx.dayofyear.values
    return pd.DataFrame({"precip": np.where(rng.random(len(idx)) < 0.3, rng.gamma(1.2, 5, len(idx)), 0),
                         "et0": np.clip(2.5 - 2.3 * np.cos(2 * np.pi * (doy - 15) / 365), 0.2, None)}, index=idx)


def _parcels():
    return pd.DataFrame([dict(layers=[("ps", 0, 250)], crop_group="maize", slope=0.06, wtd_m=1.8),
                         dict(layers=[("pł", 0, 250)], crop_group="winter_cereal", slope=0.08, wtd_m=12.0),
                         dict(layers=[("gc", 0, 250)], crop_group="potato", slope=0.12, wtd_m=0.9)])


def test_shapley_parts_sum_to_deficit():
    o = dr.run_decomposition(_parcels(), _weather(), [2010, 2011])
    total = o["baseline"] + sum(o[f] for f in dr.FACTORS)
    assert np.allclose(total, o["deficit"], atol=1e-9)


def test_reference_parcel_is_the_same_for_every_parcel():
    o = dr.run_decomposition(_parcels(), _weather(), [2010, 2011])
    assert np.allclose(o["baseline"], o["baseline"][0])


def test_shallow_groundwater_helps_and_sand_hurts():
    o = dr.run_decomposition(_parcels(), _weather(), [2010, 2011])
    assert (o["groundwater"][0] < 0).all()          # 1.8 m water table under maize on sand
    assert (o["soil"][0] > 0).all() and (o["soil"][1] < 0).all()   # sand worse, silt better than loam


def test_soil_map_codes():
    assert dr.norm_texture("l") == "pł" and dr.norm_texture("li") == "płi"
    assert dr.norm_texture("pgmp") == "pgm" and dr.norm_texture("gp") == "gp"
    assert dr.profile_from_soil_map(["pgm", None, "gl", None, None]) == [("pgm", 0, 50), ("gl", 50, 250)]
    assert dr.awc_vol("pl") >= 0.05 > dr.awc_vol("pl", fc_h=160)


def test_spin_up_year_is_not_counted_in_the_first_season():
    # code review 2.1: 2004 (spin-up) fluxes were added to 2005 (3655 instead of 1825 mm)
    dates = pd.date_range("2004-01-01", "2005-12-31")
    T = len(dates)
    out = dr.simulate(np.full(T, 5.0), np.full(T, 5.0), dates.year.to_numpy(), np.ones((1, T)),
                      np.ones((1, T), bool), np.array([200.0]), np.array([0.5]), None, None, [2005])
    assert out["etc"].shape == (1, 1)
    np.testing.assert_allclose(out["etc"][0, 0], 365 * 5.0)
    np.testing.assert_allclose(out["rain"][0, 0], 365 * 5.0)


def _one_run(T, P, et0, kc=0.35, season=False, tmean=None, taw=300.0, taw_top=60.0, d0=0.0):
    dates = pd.date_range("2010-01-01", periods=T)
    return dr.simulate(np.full(T, P) if np.isscalar(P) else np.asarray(P, float), np.full(T, et0),
                       dates.year.to_numpy(), np.full((1, T), kc), np.full((1, T), season), np.array([taw]),
                       np.array([0.55]), None, None, sorted(set(dates.year)), record=True,
                       taw_top=np.array([taw_top]), top_share=np.array([0.32]), tmean=tmean, d0_share=d0)


def test_off_season_evaporation_only_dries_the_top_layer():
    # code review 3.2: a dry off-season must not empty 1.5 m of soil
    r = _one_run(200, 0.0, 5.0)
    assert r["dr_daily"][0, -1] <= 60.0 + 1e-6
    assert np.isclose(r["dr_daily"][0, -1], r["dr_top_daily"][0, -1])
    single = dr.simulate(np.zeros(200), np.full(200, 5.0), np.full(200, 2010), np.full((1, 200), 0.35),
                         np.zeros((1, 200), bool), np.array([300.0]), np.array([0.55]), None, None, [2010],
                         record=True, d0_share=0.0)
    assert single["dr_daily"][0, -1] > 200        # the old single bucket lost far more


def test_crop_uptake_dries_the_topsoil_first():
    r = _one_run(40, 0.0, 4.0, kc=1.0, season=True)
    top = r["dr_top_daily"][0, -1] / 60.0
    sub = (r["dr_daily"][0, -1] - r["dr_top_daily"][0, -1]) / 240.0
    assert top > sub > 0


def test_snow_is_stored_and_released_by_melt():
    T = 20
    tmean = np.r_[np.full(10, -5.0), np.full(10, 5.0)]
    r = _one_run(T, np.r_[np.full(10, 3.0), np.zeros(10)], 0.0, tmean=tmean, d0=0.5)
    assert np.isclose(r["swe_daily"][0, 9], 30.0)
    assert np.isclose(r["dr_daily"][0, 9], 150.0)          # nothing reached the soil yet
    assert r["swe_daily"][0, -1] == 0 and r["dr_daily"][0, -1] < 150.0 - 29.0


def test_unknown_topsoil_is_flagged():
    assert dr.topsoil_unknown([None, None, None, "gl", None])
    assert not dr.topsoil_unknown(["ps", None, None, None, None])
    assert not dr.topsoil_unknown([None] * 5)


def test_missing_temperature_does_not_poison_the_run():
    tm = np.full(60, 5.0); tm[10] = np.nan
    r = _one_run(60, 2.0, 3.0, tmean=tm, d0=0.5)
    assert np.isfinite(r["dr_daily"]).all() and np.isfinite(r["eta_daily"]).all()
