"""Runs the Parcels analysis (`parcel_report.py`, root environment) as a subprocess.

The analysis has heavy scientific dependencies (numpy, scipy, shapely, rasterio) that the web
backend does not carry; it is called with the interpreter from `PARCELS_PYTHON`
(default `<repo>/.venv/bin/python`) and prints one JSON object to stdout.
"""

import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import IO, Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = "parcel_report.py"
TIMEOUT_S = 120.0
HARD_LIMIT_S = 900.0
CACHE_SIZE = 32

Raw = dict[str, Any]
log = logging.getLogger(__name__)


class AnalysisError(Exception):
    """Analysis failed; `status` is the HTTP status to answer with."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def python_path() -> str:
    return os.environ.get("PARCELS_PYTHON") or str(REPO_ROOT / ".venv" / "bin" / "python")


_cache: "OrderedDict[tuple[str, str, str], tuple[Raw, float]]" = OrderedDict()
_cache_lock = threading.Lock()
_key_locks: dict[tuple[str, str, str], threading.Lock] = {}


@dataclass
class _Job:
    proc: "subprocess.Popen[bytes]"
    out: IO[bytes]
    err: IO[bytes]
    started: float


# A run that exceeds TIMEOUT_S (first use in a new powiat downloads ~50-100 MB of BDOT10k and
# terrain sheets) keeps running in the background with its output in temporary files, so the
# caches fill up; the next request for the same key picks the result up.
_jobs: dict[tuple[str, str, str], _Job] = {}


def _start(parcel_id: str, analysis_date: date, crop: str) -> _Job:
    cmd = [python_path(), SCRIPT, parcel_id, "--date", analysis_date.isoformat(), "--crop", crop]
    out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(cmd, cwd=REPO_ROOT, stdout=out, stderr=err)
    except OSError as e:
        out.close()
        err.close()
        raise AnalysisError(500, f"Nie można uruchomić modułu analizy: {e}") from e
    return _Job(proc, out, err, time.monotonic())


def _run(parcel_id: str, analysis_date: date, crop: str) -> tuple[Raw, float]:
    key = (parcel_id, analysis_date.isoformat(), crop)
    job = _jobs.get(key) or _start(parcel_id, analysis_date, crop)
    _jobs[key] = job
    try:
        returncode = job.proc.wait(timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired as e:
        if time.monotonic() - job.started > HARD_LIMIT_S:
            job.proc.kill()
            job.proc.wait()
            _jobs.pop(key, None)
        raise AnalysisError(
            504,
            "Pierwsza analiza w tym rejonie pobiera duże pliki danych (model terenu, mapa "
            "topograficzna). Pobieranie trwa dalej – spróbuj ponownie za 2–3 minuty.",
        ) from e
    _jobs.pop(key, None)
    elapsed = time.monotonic() - job.started
    job.out.seek(0)
    job.err.seek(0)
    stdout = job.out.read().decode("utf-8", errors="replace")
    stderr = job.err.read().decode("utf-8", errors="replace")
    job.out.close()
    job.err.close()
    proc = subprocess.CompletedProcess(job.proc.args, returncode, stdout, stderr)
    out = proc.stdout.strip().splitlines()
    try:
        raw: Raw = json.loads(out[-1]) if out else {}
    except json.JSONDecodeError:
        raw = {}
    if proc.returncode == 3 or raw.get("error") == "not_found":
        raise AnalysisError(404, "Nie znaleziono działki o podanym identyfikatorze.")
    if proc.returncode == 4 or raw.get("error") == "terrain_failed":
        raise AnalysisError(
            502,
            "Nie udało się pobrać modelu terenu (GUGiK NMT) ani danych BDOT10k dla tej działki. "
            "Spróbuj ponownie później.",
        )
    if proc.returncode != 0 or not raw or "error" in raw:
        log.warning(
            "analysis %s failed (exit %s): %s", parcel_id, proc.returncode, proc.stderr[-2000:]
        )
        raise AnalysisError(
            502,
            "Źródło danych nie odpowiada lub zwróciło błąd. Spróbuj ponownie za chwilę.",
        )
    return raw, elapsed


def run_report(parcel_id: str, analysis_date: date, crop: str) -> tuple[Raw, float]:
    """Raw analysis JSON and its compute time, cached per (parcel, date, crop)."""
    key = (parcel_id, analysis_date.isoformat(), crop)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        lock = _key_locks.setdefault(key, threading.Lock())
    with lock:  # identical concurrent requests wait for one run
        with _cache_lock:
            if key in _cache:
                return _cache[key]
        result = _run(parcel_id, analysis_date, crop)
        with _cache_lock:
            _cache[key] = result
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
            _key_locks.pop(key, None)
    return result


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
