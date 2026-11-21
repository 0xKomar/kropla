import os
import sys
import time
from datetime import date
from pathlib import Path

import pytest

from kowr_api import analysis_runner

DAY = date(2024, 6, 15)


def test_missing_model_interpreter_explains_local_setup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(analysis_runner, "python_path", lambda: str(tmp_path / "missing"))
    with pytest.raises(analysis_runner.AnalysisError) as failed:
        analysis_runner._run("missing-environment", DAY, "maize", tmp_path / "progress.json")
    assert failed.value.status == 500
    assert "Brakuje środowiska analizy" in failed.value.detail


def configure_worker(monkeypatch: pytest.MonkeyPatch, script: Path) -> None:
    analysis_runner.clear_cache()
    monkeypatch.setattr(analysis_runner, "SCRIPT", str(script))
    monkeypatch.setattr(analysis_runner, "python_path", lambda: sys.executable)
    monkeypatch.setattr(analysis_runner, "WAIT_S", 0.02)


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

progress = Path(sys.argv[-1])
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
