import json
from unittest import TestCase
from unittest.mock import patch

from shapely.geometry import box, mapping

from dzialki import natura2000

PARCEL = box(1000, 1000, 1100, 1100)


def collection(*features) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": list(features)}).encode()


def feature(code: str, name: str, geom) -> dict:
    return {"type": "Feature", "geometry": mapping(geom) if geom is not None else None,
            "properties": {"kod": code, "nazwa": name}}


def by_layer(responses: dict[str, bytes]):
    calls = []

    def fake_get(url, params, **kwargs):
        calls.append((url, params, kwargs))
        return responses[params["typeNames"]]

    return fake_get, calls


class Natura2000Tests(TestCase):
    def test_reports_sites_that_intersect_the_parcel(self):
        fake, calls = by_layer({
            "GDOS:ObszarySpecjalnejOchrony": collection(
                feature("PLB260001", "Dolina Nidy", box(1050, 900, 2000, 2000)),
            ),
            "GDOS:SpecjalneObszaryOchrony": collection(
                feature("PLH260003", "Ostoja Nidziańska", box(1090, 1090, 1500, 1500)),
            ),
        })
        with patch.object(natura2000.sources, "cached_get", side_effect=fake):
            result = natura2000.check(PARCEL)

        self.assertEqual(result, {
            "checked": True, "in_site": True,
            "sites": [
                {"code": "PLB260001", "name": "Dolina Nidy", "kind": "OSO"},
                {"code": "PLH260003", "name": "Ostoja Nidziańska", "kind": "SOO"},
            ],
            "source": "GDOŚ WFS sdi.gdos.gov.pl", "error": None,
        })
        url, params, kwargs = calls[0]
        self.assertEqual(url, "https://sdi.gdos.gov.pl/wfs")
        self.assertEqual(params["bbox"], "1000.0,1000.0,1100.0,1100.0,EPSG:2180")
        self.assertEqual(params["srsName"], "EPSG:2180")
        self.assertEqual(params["outputFormat"], "application/json")
        self.assertLessEqual(max(kwargs["timeout"]), 30)
        self.assertIs(kwargs["validate"], natura2000._is_feature_collection)

    def test_bbox_hit_without_real_overlap_is_not_a_site(self):
        # L-shaped site whose bbox covers the parcel but whose polygon does not touch it
        l_shape = box(800, 800, 1300, 950).union(box(1200, 800, 1300, 1300))
        fake, _ = by_layer({
            "GDOS:ObszarySpecjalnejOchrony": collection(feature("PLB000001", "Obok", l_shape)),
            "GDOS:SpecjalneObszaryOchrony": collection(feature("PLH000002", "Bez geometrii", None)),
        })
        with patch.object(natura2000.sources, "cached_get", side_effect=fake):
            result = natura2000.check(PARCEL)

        self.assertTrue(result["checked"])
        self.assertFalse(result["in_site"])
        self.assertEqual(result["sites"], [])
        self.assertIsNone(result["error"])

    def test_shared_boundary_or_sliver_is_not_a_site(self):
        fake, _ = by_layer({
            # touches the parcel's east edge only
            "GDOS:ObszarySpecjalnejOchrony": collection(
                feature("PLB000003", "Styk", box(1100, 1000, 1200, 1100)),
            ),
            # 0.5 m^2 sliver from digitising differences
            "GDOS:SpecjalneObszaryOchrony": collection(
                feature("PLH000004", "Szczelina", box(1099.995, 1000, 1200, 1100)),
            ),
        })
        with patch.object(natura2000.sources, "cached_get", side_effect=fake):
            result = natura2000.check(PARCEL)

        self.assertTrue(result["checked"])
        self.assertFalse(result["in_site"])

    def test_network_failure_is_reported_as_unchecked(self):
        with patch.object(natura2000.sources, "cached_get",
                          side_effect=RuntimeError("giving up on https://sdi.gdos.gov.pl/wfs")):
            result = natura2000.check(PARCEL)

        self.assertFalse(result["checked"])
        self.assertFalse(result["in_site"])
        self.assertEqual(result["sites"], [])
        self.assertEqual(result["source"], natura2000.SOURCE)
        self.assertIn("RuntimeError", result["error"])

    def test_exception_report_is_not_trusted(self):
        report = b'<?xml version="1.0"?><ows:ExceptionReport><ows:Exception/></ows:ExceptionReport>'
        self.assertFalse(natura2000._is_feature_collection(report))
        self.assertTrue(natura2000._is_feature_collection(collection()))
        with patch.object(natura2000.sources, "cached_get", return_value=report):
            result = natura2000.check(PARCEL)

        self.assertFalse(result["checked"])
        self.assertIn("FeatureCollection", result["error"])

    def test_both_layers_share_one_time_budget(self):
        with patch.object(natura2000.sources, "cached_get", return_value=collection()) as get:
            natura2000.check(PARCEL)

        deadlines = [c.kwargs["deadline"] for c in get.call_args_list]
        self.assertEqual(len(deadlines), len(natura2000.LAYERS))
        self.assertEqual(len(set(deadlines)), 1)

    def test_exhausted_budget_is_unchecked(self):
        with patch.object(natura2000.sources, "cached_get",
                          side_effect=TimeoutError("Source request budget exhausted")):
            result = natura2000.check(PARCEL)

        self.assertFalse(result["checked"])
        self.assertIn("TimeoutError", result["error"])

    def test_empty_geometry_is_unchecked_without_requests(self):
        with patch.object(natura2000.sources, "cached_get") as get:
            result = natura2000.check(box(0, 0, 1, 1).intersection(box(5, 5, 6, 6)))

        get.assert_not_called()
        self.assertFalse(result["checked"])
