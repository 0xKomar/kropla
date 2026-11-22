"""Optional compiled priority flood and D8 kernel, shipped in the web image."""
import ctypes
from functools import cache
from pathlib import Path

import numpy as np


@cache
def load_kernel(path=Path(__file__).with_name("_terrain_flow.so")):
    if not path.exists():
        return None
    kernel = ctypes.CDLL(str(path)).terrain_flow_v1
    grid = np.ctypeslib.ndpointer(dtype=np.float64, ndim=2, flags=("C_CONTIGUOUS", "ALIGNED", "WRITEABLE"))
    indices = np.ctypeslib.ndpointer(dtype=np.int64, ndim=2, flags=("C_CONTIGUOUS", "ALIGNED", "WRITEABLE"))
    kernel.argtypes = [grid, indices, grid, ctypes.c_int, ctypes.c_int, ctypes.c_double, ctypes.c_double]
    kernel.restype = ctypes.c_int
    return kernel


def compute(kernel, z, cell, epsilon):
    filled = np.array(z, dtype=np.float64, copy=True, order="C")
    receivers = np.empty(filled.shape, dtype=np.int64)
    accumulation = np.empty_like(filled)
    if kernel(filled, receivers, accumulation, *filled.shape, cell, epsilon):
        raise MemoryError("Failed to allocate native terrain flow workspace")
    return filled, receivers, accumulation
