from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from dzialki import _native_flow, terrain


@pytest.fixture(scope="module")
def kernel(tmp_path_factory):
    compiler = shutil.which("c++")
    if not compiler:
        pytest.skip("Native parity test needs a C++17 compiler")
    source = Path(_native_flow.__file__).with_name("terrain_flow.cpp")
    library = tmp_path_factory.mktemp("terrain") / "_terrain_flow.so"
    subprocess.run([compiler, "-std=c++17", "-O3", "-fPIC", "-shared",
                    str(source), "-o", str(library)], check=True)
    return _native_flow.load_kernel(library)


def assert_matches_reference(grid, cell):
    before = grid.copy()
    filled = terrain.priority_flood(grid)
    expected = (filled, *terrain.d8_flow(filled, cell))
    for actual, reference in zip(terrain.surface_flow(grid, cell), expected, strict=True):
        assert actual.dtype == reference.dtype
        np.testing.assert_array_equal(actual.view("uint64"), reference.view("uint64"))
    np.testing.assert_array_equal(grid, before)


def test_native_flow(kernel, monkeypatch):
    monkeypatch.setattr(_native_flow, "load_kernel", lambda: kernel)
    rng = np.random.default_rng(3021)
    # Quantized LiDAR, ties, flats, interior pits and missing boundary cells.
    grid = rng.integers(95, 104, size=(39, 67)).astype("float32")
    grid[5:15, 12:25] = 92
    grid[3::7, ::11] = np.nan
    for terrain_window in [grid, grid[::-2, ::2], grid[:1], grid[:, :1], grid[:1, :1]]:
        for cell in (0.5, 1.0, 5.0):
            assert_matches_reference(terrain_window, cell)


def test_source_checkout_fallback(monkeypatch, tmp_path):
    assert _native_flow.load_kernel(tmp_path / "missing.so") is None
    monkeypatch.setattr(_native_flow, "load_kernel", lambda: None)
    assert_matches_reference(np.ones((5, 7)), 1.0)
