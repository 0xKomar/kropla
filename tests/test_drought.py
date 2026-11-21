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
