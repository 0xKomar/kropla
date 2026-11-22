import os
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, uldk, uldk_transport
from kowr_api.main import app

DAY = date(2024, 6, 15)
PARCEL = uldk.Parcel(
    id="200702_2.0006.118",
    number="118",
    precinct="Czaplice",
    commune="Czyżew",
    county="wysokomazowiecki",
    voivodeship="podlaskie",
    source_url=uldk_transport.EGIB_WFS_URL,
    polygons=[
        [
            [
                (22.321987654, 52.782123456),
                (22.33, 52.78),
                (22.33, 52.79),
                (22.321987654, 52.782123456),
            ]
        ],
    ],
)


def test_missing_model_interpreter_explains_local_setup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(analysis_runner, "python_path", lambda: str(tmp_path / "missing"))
    monkeypatch.setattr(uldk, "by_id", lambda _: PARCEL)
    with pytest.raises(analysis_runner.AnalysisError) as failed:
        analysis_runner._run(
            "missing-environment", DAY, "maize", tmp_path / "progress.json", "native"
        )
    assert failed.value.status == 500
    assert "Brakuje środowiska analizy" in failed.value.detail


def configure_worker(monkeypatch: pytest.MonkeyPatch, script: Path) -> None:
    analysis_runner.clear_cache()
    monkeypatch.setattr(analysis_runner, "SCRIPT", str(script))
    monkeypatch.setattr(analysis_runner, "python_path", lambda: sys.executable)
    monkeypatch.setattr(analysis_runner, "WAIT_S", 0.02)
    monkeypatch.setattr(uldk, "by_id", lambda _: PARCEL)


def test_running_job_exposes_snapshot_and_reuses_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    script = tmp_path / "worker.py"
    script.write_text(
        """
import json
import os
import sys
import time
from pathlib import Path

progress = Path(sys.argv[sys.argv.index("--progress-file") + 1])
payload = {"pid": os.getpid(), "phase": "terrain"}
staging = progress.with_suffix(".tmp")
staging.write_text(json.dumps(payload))
staging.replace(progress)
while not Path(__file__).with_name("release").exists():
    time.sleep(0.01)
print(json.dumps({**payload, "phase": "complete"}))
""",
        encoding="utf-8",
    )
    configure_worker(monkeypatch, script)
    monkeypatch.setattr(analysis_runner, "HARD_LIMIT_S", 3.0)
    release = tmp_path / "release"

    try:
        first = analysis_runner.run_report("terrain-test", DAY, "maize")
        assert isinstance(first, analysis_runner.PendingAnalysis)
        pending = first
        limit = time.monotonic() + 2
        while pending.partial is None and time.monotonic() < limit:
            time.sleep(0.01)
            current = analysis_runner.run_report("terrain-test", DAY, "maize")
            assert isinstance(current, analysis_runner.PendingAnalysis)
            pending = current
        assert pending.partial is not None
        assert pending.partial["phase"] == "terrain"
    finally:
        release.touch()

    result = analysis_runner.run_report("terrain-test", DAY, "maize")
    limit = time.monotonic() + 2
    while isinstance(result, analysis_runner.PendingAnalysis) and time.monotonic() < limit:
        time.sleep(0.01)
        result = analysis_runner.run_report("terrain-test", DAY, "maize")
    assert not isinstance(result, analysis_runner.PendingAnalysis)
    assert result[0] == {"pid": pending.partial["pid"], "phase": "complete"}
    analysis_runner.clear_cache()


@pytest.mark.skipif(os.name != "posix", reason="Checks POSIX process reaping")
def test_hard_deadline_reaps_worker_and_is_visible_to_later_poll(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    script = tmp_path / "worker.py"
    script.write_text(
        """
import os
import time
from pathlib import Path

Path(__file__).with_name("pid").write_text(str(os.getpid()))
time.sleep(30)
""",
        encoding="utf-8",
    )
    configure_worker(monkeypatch, script)
    monkeypatch.setattr(analysis_runner, "HARD_LIMIT_S", 0.8)

    pending = analysis_runner.run_report("timeout-test", DAY, "maize")
    assert isinstance(pending, analysis_runner.PendingAnalysis)
    # Leave the job unpolled for longer than its hard limit. It must stop by itself.
    time.sleep(1.0)
    pid = int((tmp_path / "pid").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)

    with pytest.raises(analysis_runner.AnalysisError) as failed:
        analysis_runner.run_report("timeout-test", DAY, "maize")
    assert failed.value.status == 504
    analysis_runner.clear_cache()


@pytest.mark.parametrize("selected", [True, False])
def test_verified_parcel_reaches_report_worker_at_full_precision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, selected: bool
) -> None:
    script = tmp_path / "worker.py"
    script.write_text(
        "from pathlib import Path\nimport sys\n"
        "path = sys.argv[sys.argv.index('--selected-parcel') + 1]\n"
        "print(Path(path).read_text(encoding='utf-8'))\n",
        encoding="utf-8",
    )
    configure_worker(monkeypatch, script)
    monkeypatch.setattr(analysis_runner, "WAIT_S", 3.0)
    lookups = []

    def by_id(parcel_id: str) -> uldk.Parcel:
        assert parcel_id == PARCEL.id
        lookups.append(parcel_id)
        return PARCEL

    monkeypatch.setattr(uldk, "by_id", by_id)
    if selected:
        monkeypatch.setattr(uldk, "at_point", lambda *_: PARCEL)
        with TestClient(app) as client:
            response = client.get("/api/parcels/at", params={"lon": 22.33, "lat": 52.78})
        assert response.status_code == 200
        assert response.json()["id"] == PARCEL.id

    try:
        result = analysis_runner.run_report(PARCEL.id, DAY, "maize")
        assert not isinstance(result, analysis_runner.PendingAnalysis)
        raw, _ = result
        assert raw["polygons"][0][0][0] == [22.321987654, 52.782123456]
        assert raw["commune"] == "Czyżew"
        assert raw["source_url"] == uldk_transport.EGIB_WFS_URL
        assert lookups == ([] if selected else [PARCEL.id])
    finally:
        analysis_runner.clear_cache()


def test_combined_report_passes_all_selections_and_reuses_order_independent_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    other = replace(PARCEL, id="200702_2.0006.119", number="119")
    parcels = {PARCEL.id: PARCEL, other.id: other}
    script = tmp_path / "worker.py"
    script.write_text(
        "from pathlib import Path\nimport sys\n"
        "path = sys.argv[sys.argv.index('--selected-parcel') + 1]\n"
        "print(Path(path).read_text(encoding='utf-8'))\n",
        encoding="utf-8",
    )
    configure_worker(monkeypatch, script)
    monkeypatch.setattr(analysis_runner, "WAIT_S", 3.0)
    monkeypatch.setattr(uldk, "by_id", lambda parcel_id: parcels[parcel_id])
    try:
        result = analysis_runner.run_report(
            other.id, DAY, "maize", "overview", (other.id, PARCEL.id)
        )
        assert not isinstance(result, analysis_runner.PendingAnalysis)
        raw, elapsed = result
        assert raw["id"] == PARCEL.id
        assert [member["id"] for member in raw["members"]] == [PARCEL.id, other.id]
        again = analysis_runner.run_report(
            PARCEL.id, DAY, "maize", "overview", (PARCEL.id, other.id)
        )
        assert again == (raw, elapsed)
    finally:
        analysis_runner.clear_cache()
