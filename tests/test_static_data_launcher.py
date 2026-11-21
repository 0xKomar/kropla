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
        "PARCELS_IMGW_STATIC_URL": release + "/imgw",
        "PARCELS_SOILGRIDS_STATIC_URL": release + "/soilgrids/retention.tif",
    }
    for name in expected.keys() - {"PARCELS_EGIB_PACKS"}:
        monkeypatch.delenv(name, raising=False)
    environment = prepared_env(None)
    assert {name: environment[name] for name in expected} == expected


def test_imgw_release_atomic_install_and_checksum(tmp_path, monkeypatch):
    from webapp import imgw_release

    prepared = tmp_path / "prepared"
    partition = prepared / "v1/daily/2024/200.npz"
    partition.parent.mkdir(parents=True)
    partition.write_bytes(b"expected prepared data")
    dist = tmp_path / "dist"
    imgw_release.build(prepared, dist)
    downloads = []

    def read(url, max_bytes):
        downloads.append(url)
        return (dist / url.split("/")[-1]).read_bytes()

    monkeypatch.setattr(imgw_release, "_fetch", read)
    cache = tmp_path / "cache"
    installed = imgw_release.bootstrap("https://fixed.example/v1/imgw", cache)
    assert (installed / "v1/daily/2024/200.npz").read_bytes() == partition.read_bytes()
    assert imgw_release.bootstrap("https://fixed.example/v1/imgw", cache) == installed
    assert sum(name.endswith("partitions.zip") for name in downloads) == 1
    (dist / "partitions.zip").write_bytes(b"tampered")
    import pytest

    with pytest.raises(ValueError, match="checksum"):
        imgw_release.bootstrap("https://fixed.example/v1/imgw", tmp_path / "fresh")
