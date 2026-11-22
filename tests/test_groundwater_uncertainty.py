from unittest import TestCase

import numpy as np

from dzialki import groundwater as gw


class LocalUncertaintyTests(TestCase):
    def test_local_band_is_calibrated_on_held_out_wells(self):
        chk = gw.wtd_uncertainty_check()
        # +-1 local error should hold ~68 % of the wells' own leave-one-out errors
        self.assertGreater(chk["coverage_local_band_%"], 60)
        self.assertLess(chk["coverage_local_band_%"], 76)
        self.assertGreater(chk["coverage_local_band_%"], chk["coverage_national_2.1m_%"])

    def test_far_from_wells_falls_back_to_the_national_spread_and_is_flagged(self):
        u = gw.wtd_uncertainty([0.0], [0.0])          # far outside Poland
        self.assertEqual(u["flag"][0], "no_wells_nearby")
        self.assertAlmostEqual(u["err_m"][0], 1.4826 * gw._loo_errors()["global_err"])

    def test_brody_shallow_perched_table_is_flagged(self):
        from pyproj import Transformer
        e, n = Transformer.from_crs(4326, 2180, always_xy=True).transform(16.299, 52.434)
        self.assertEqual(gw.wtd_uncertainty([e], [n])["flag"][0], "large_local_error")
