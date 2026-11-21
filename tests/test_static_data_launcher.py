from webapp.dev import prepared_env


def test_version_url_discovers_sources_and_preserves_explicit_overrides(monkeypatch):
    release = "https://data.example.org/parcels/version-1"
    monkeypatch.setenv("PARCELS_STATIC_DATA_URL", release + "/")
    monkeypatch.setenv("PARCELS_EGIB_PACKS", "/srv/verified-egib")
    expected = {
        "PARCELS_BDOT_PACKS": release + "/bdot",
        "KOWR_NMT_COG_BASE_URL": release + "/nmt",
        "PARCELS_EGIB_PACKS": "/srv/verified-egib",
        "PARCELS_SWI_STATIC_URL": release + "/swi",
    }
    for name in expected.keys() - {"PARCELS_EGIB_PACKS"}:
        monkeypatch.delenv(name, raising=False)
    environment = prepared_env(None)
    assert {name: environment[name] for name in expected} == expected
