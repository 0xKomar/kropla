import numpy as np

from dzialki import shelter


def test_reduction_curves():
    x = np.array([0.5, 3, 8, 12, 16])
    por = shelter.reduction(x, np.full(5, 2))
    den = shelter.reduction(x, np.full(5, 1))
    assert por[1] == 0.5 and por[-1] == 0 and por[2] > por[3] > 0
    assert den[1] == 0.6 and den[3] == 0 and den[-1] == 0


def test_segment_shelters_downwind_only():
    seg = ((0.0, 0.0), (0.0, 100.0))                      # north-south row at x = 0
    px, py = np.array([30.0, -30.0]), np.array([50.0, 50.0])
    r = shelter.segment_shelter(px, py, seg, [270.0])     # wind from the west
    assert r[0, 0] == 0.5 and r[0, 1] == 0.0              # 3 H east is sheltered, west side is not
