import json
from unittest import TestCase

import numpy as np

import drought_causes as dc
from dzialki import drought as dr


def run(baseline, contrib, deficit, all_runs=None):
    """Fake decomposition: [parcel, year] arrays, one dry year."""
    R = {"baseline": np.array(baseline, float)[:, None], "deficit": np.array(deficit, float)[:, None]}
    for i, f in enumerate(dr.FACTORS):
        R[f] = np.array([c[i] for c in contrib], float)[:, None]
    if all_runs is not None:
        R["all_runs"] = np.array(all_runs, float)
    return R


class MainCauseTests(TestCase):
    dmask = np.array([True])

    def test_zero_deficit_parcel_has_no_cause_even_with_offsetting_terms(self):
        # grass parcel from the code review: crop +40.8, groundwater -34.9, soil -6.0, deficit 0
        R = run([0.0, 0.0], [(-6.0, 0.0, -34.9, 40.8), (0, 0, 0, 0)], [0.0, 0.0])
        self.assertEqual(dc.main_cause_of(R, self.dmask).tolist(), ["none", "none"])

    def test_largest_positive_contribution_wins_with_fixed_tie_break(self):
        R = run([10.0, 5.0], [(30.0, 0, -5, 0), (5.0, 0, 0, 0)], [35.0, 10.0])
        self.assertEqual(dc.main_cause_of(R, self.dmask).tolist(), ["soil", "climate"])

    def test_crop_switch_gain_is_simulated_and_never_exceeds_the_deficit(self):
        full, no_crop = 15, 15 ^ 8
        runs = np.zeros((3, 16, 1))
        runs[:, full, 0] = [3.1, 0.0, 50.0]      # actual deficit
        runs[:, no_crop, 0] = [-20.0, 5.0, 30.0]  # counterfactual winter cereal (can be below 0 after offsets)
        gain = dc.crop_switch_gain({"all_runs": runs}, self.dmask)
        np.testing.assert_allclose(gain, [3.1, 0.0, 20.0])


class JsonTests(TestCase):
    def test_outputs_are_strict_json(self):
        txt = dc.dumps({"r": float("nan"), "x": [np.float64(1.5), np.inf], "n": np.int64(3), "b": np.bool_(True)})
        self.assertEqual(json.loads(txt), {"r": None, "x": [1.5, None], "n": 3, "b": True})


def test_no_crop_switch_is_recommended_on_grassland():
    import pandas as pd
    base = dict(wtd_m=10.0, ditch_m=np.nan, c_runoff=0.0, residual_after_retention_mm=0.0,
                **{f"gain_{k}_mm": 0.0 for k in dc.MEASURES})
    grass = pd.Series({**base, "crop_group": "grass", "gain_crop_switch_mm": 80.0})
    maize = pd.Series({**base, "crop_group": "maize", "gain_crop_switch_mm": 80.0})
    assert not [x for x in dc.recommend(grass) if x["step"] == "agrotechnics"]
    barley = pd.Series({**base, "crop_group": "winter_barley", "gain_crop_switch_mm": 27.0})
    assert not [x for x in dc.recommend(barley) if x["step"] == "agrotechnics"]
    assert [x for x in dc.recommend(maize) if x["step"] == "agrotechnics"]
