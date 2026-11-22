"""Run the root Parcels model without bringing its dependencies into the web backend."""

import json
import logging
import os
import signal
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from kowr_api import uldk
from kowr_api.report_models import TerrainMode
from kowr_api.uldk_transport import DETAILS as ULDK_DETAILS

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = "parcel_report.py"
WAIT_S = 30.0
HARD_LIMIT_S = 900.0
MAX_ACTIVE = 2
CACHE_SIZE = 32
ERROR_TTL_S = 10.0
SELECTION_TTL_S = 15 * 60
SELECTION_LIMIT = 128

type Raw = dict[str, Any]
type Key = tuple[tuple[str, ...], str, str, TerrainMode]
type Result = tuple[Raw, float]

log = logging.getLogger(__name__)


class AnalysisError(Exception):
    """Analysis failed with the given HTTP status."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class PendingAnalysis:
    partial: Raw | None
    elapsed_s: float


@dataclass(frozen=True)
class _Job:
    future: Future[Result]
    workspace: tempfile.TemporaryDirectory[str]
    progress: Path
    started: float


_cache: OrderedDict[Key, Result | tuple[AnalysisError, float]] = OrderedDict()
_jobs: dict[Key, _Job] = {}
_selections: OrderedDict[str, tuple[uldk.Parcel, float]] = OrderedDict()
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=MAX_ACTIVE, thread_name_prefix="parcel-report")


def python_path() -> str:
    executable = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    return os.environ.get("PARCELS_PYTHON") or str(REPO_ROOT / ".venv" / executable)


def remember_parcel(parcel: uldk.Parcel) -> None:
    """Keep an official selection for the subsequent analysis request."""
    with _lock:
        _selections[parcel.id] = (parcel, time.monotonic() + SELECTION_TTL_S)
        _selections.move_to_end(parcel.id)
        while len(_selections) > SELECTION_LIMIT:
            _selections.popitem(last=False)


def _resolve_parcel(parcel_id: str) -> uldk.Parcel:
    with _lock:
        selected = _selections.get(parcel_id)
        if selected is not None:
            selected_parcel, expires = selected
            if expires > time.monotonic():
                _selections.move_to_end(parcel_id)
                return selected_parcel
            del _selections[parcel_id]
    try:
        parcel = uldk.by_id(parcel_id)
    except uldk.UldkError as error:
        raise AnalysisError(error.status, ULDK_DETAILS[error.status]) from error
    if parcel is None:
        raise AnalysisError(404, "Nie znaleziono działki o podanym identyfikatorze.")
    return parcel


def _run(
    parcel_id: str,
    analysis_date: date,
    crop: str,
    progress: Path,
    terrain_mode: TerrainMode,
    member_ids: tuple[str, ...] | None = None,
) -> Result:
    cmd = [
        python_path(),
        SCRIPT,
        parcel_id,
        "--date",
        analysis_date.isoformat(),
        "--crop",
        crop,
        "--progress-file",
        str(progress),
        "--terrain-mode",
        terrain_mode,
    ]
    started = time.monotonic()
    parcels = [_resolve_parcel(pid) for pid in (member_ids or (parcel_id,))]
    parcel = parcels[0]
    selection = asdict(parcel)
    if member_ids is not None:
        selection["members"] = [asdict(member) for member in parcels]
    parcel_path = progress.with_name("parcel.json")
    parcel_path.write_text(json.dumps(selection, allow_nan=False), encoding="utf-8")
    cmd.extend(("--selected-parcel", str(parcel_path)))
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.Popen(
                cmd, cwd=REPO_ROOT, stdout=out, stderr=err, start_new_session=(os.name == "posix")
            )
        except FileNotFoundError as exc:
            log.warning("Parcel analysis interpreter is missing")
            raise AnalysisError(
                500,
                "Brakuje środowiska analizy. Uruchom Parcels według instrukcji w webapp/README.md.",
            ) from exc
        except OSError as exc:
            log.warning("Could not start parcel analysis: %s", exc)
            raise AnalysisError(500, "Nie można uruchomić modułu analizy.") from exc
        try:
            returncode = proc.wait(timeout=HARD_LIMIT_S)
        except subprocess.TimeoutExpired as exc:
            try:
                if os.name == "posix":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
            except ProcessLookupError:
                pass
            proc.wait()
            raise AnalysisError(
                504,
                "Analiza została przerwana po przekroczeniu limitu czasu. "
                "Zachowaliśmy dane widoczne na mapie.",
            ) from exc
        elapsed = time.monotonic() - started
        out.seek(0)
        err.seek(max(0, err.tell() - 2000))
        stdout = out.read().decode("utf-8", errors="replace").strip().splitlines()
        stderr = err.read().decode("utf-8", errors="replace")

    try:
        decoded = json.loads(stdout[-1]) if stdout else None
    except json.JSONDecodeError:
        decoded = None
    raw: Raw = decoded if isinstance(decoded, dict) else {}
    if returncode == 3 or raw.get("error") == "not_found":
        raise AnalysisError(404, "Nie znaleziono działki o podanym identyfikatorze.")
    if returncode != 0 or not raw or "error" in raw:
        log.warning("Analysis %s failed (exit %s): %s", parcel_id, returncode, stderr)
        if raw.get("error") == "terrain_coverage_unavailable":
            raise AnalysisError(
                502,
                "Brakuje zgodnego NMT o rozdzielczości 1 m lub lepszej dla całej działki "
                "i bufora 300 m. Wybierz podgląd terenu 5 m, aby otrzymać ogólną ocenę wody."
                if terrain_mode == "native"
                else "Brakuje zgodnych danych wysokościowych dla całej działki i jej otoczenia.",
            )
        if raw.get("error") == "invalid_selection":
            raise AnalysisError(422, str(raw.get("message") or "Nie można połączyć tych działek."))
        if raw.get("error") == "terrain_failed":
            raise AnalysisError(502, "Nie udało się przygotować danych o terenie działki.")
        if raw.get("source") == "uldk":
            upstream_status = raw.get("http_status")
            status = upstream_status if isinstance(upstream_status, int) else 502
            raise AnalysisError(
                status if status in ULDK_DETAILS else 502,
                ULDK_DETAILS.get(status, ULDK_DETAILS[502]),
            )
        raise AnalysisError(502, "Źródło danych nie odpowiada lub zwróciło błąd.")
    log.debug("Parcel analysis completed in %.2fs; stages: %s", elapsed, raw.get("timing_s"))
    return raw, elapsed


def _finish(key: Key, job: _Job) -> None:
    try:
        completed: Result | tuple[AnalysisError, float] = job.future.result()
    except AnalysisError as error:
        completed = (AnalysisError(error.status, error.detail), time.monotonic() + ERROR_TTL_S)
    except Exception:
        log.exception("Unexpected parcel analysis failure")
        completed = (
            AnalysisError(500, "Nie można uruchomić modułu analizy."),
            time.monotonic() + ERROR_TTL_S,
        )

    with _lock:
        _jobs.pop(key, None)
        _cache[key] = completed
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    job.workspace.cleanup()


def run_report(
    parcel_id: str,
    analysis_date: date,
    crop: str,
    terrain_mode: TerrainMode = "native",
    member_ids: tuple[str, ...] | None = None,
) -> Result | PendingAnalysis:
    """Wait briefly for a new job, or poll an active job with the same parcel, date and crop."""
    ids = tuple(sorted(member_ids)) if member_ids is not None else (parcel_id,)
    key = (ids, analysis_date.isoformat(), crop, terrain_mode)
    with _lock:
        cached = _cache.get(key)
        if cached is not None:
            result, timestamp = cached
            if isinstance(result, AnalysisError):
                if time.monotonic() < timestamp:
                    raise AnalysisError(result.status, result.detail)
                del _cache[key]
            else:
                _cache.move_to_end(key)
                return result, timestamp

        job = _jobs.get(key)
        first_request = job is None
        if job is None:
            if len(_jobs) >= MAX_ACTIVE:
                raise AnalysisError(503, "Trwa zbyt wiele analiz. Spróbuj ponownie za chwilę.")
            workspace = tempfile.TemporaryDirectory(prefix="kowr-report-")
            progress = Path(workspace.name) / "terrain.json"
            future = (
                _pool.submit(_run, ids[0], analysis_date, crop, progress, terrain_mode, ids)
                if member_ids is not None
                else _pool.submit(_run, parcel_id, analysis_date, crop, progress, terrain_mode)
            )
            job = _Job(future, workspace, progress, time.monotonic())
            _jobs[key] = job
    if first_request:
        job.future.add_done_callback(lambda _: _finish(key, job))
    try:
        return job.future.result(timeout=WAIT_S if first_request else 0)
    except TimeoutError:
        try:
            decoded = json.loads(job.progress.read_bytes())
        except (OSError, ValueError):
            decoded = None
        partial: Raw | None = decoded if isinstance(decoded, dict) else None
        return PendingAnalysis(partial, time.monotonic() - job.started)
    except AnalysisError:
        raise
    except Exception as exc:
        log.exception("Unexpected parcel analysis failure")
        raise AnalysisError(500, "Nie można uruchomić modułu analizy.") from exc


def clear_cache() -> None:
    with _lock:
        _cache.clear()
        _selections.clear()
