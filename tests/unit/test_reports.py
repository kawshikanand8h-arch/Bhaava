import asyncio

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.experiments import ExperimentConfiguration, ExperimentStore, new_run
from bhaava.services.reports import reports, write_reports


def test_synthetic_report_isolation_and_integrity(tmp_path, monkeypatch):
    store = ExperimentStore(tmp_path)
    doc = asyncio.run(store.execute(new_run(ExperimentConfiguration(budget=1))))
    monkeypatch.setenv("SARVAM_API_KEY", "do-not-export")
    folder = write_reports(store, doc)
    files = list(folder.glob("*.md"))
    assert len(files) == 3 and all(not p.stat().st_mode & 0o077 for p in files)
    report = (folder / "EVALUATION_REPORT.md").read_text()
    pending, synthetic = report.split("## Synthetic fixture")
    assert "Awaiting independent evaluation" in pending and "F0" not in pending
    assert "1/1 fresh successes" in synthetic and "F0 440." in synthetic
    assert "do-not-export" not in "".join(p.read_text() for p in files)
    assert "pending" in (folder / "BETA_FEEDBACK.md").read_text()
    next((store.folder / "audio").glob("*.wav")).unlink()
    assert "measurements N/A" in reports(store, doc)["EVALUATION_REPORT.md"]
    monkeypatch.setattr(Fixture, "capabilities", Fixture.capabilities.model_copy(update={"allow_sheet": False}))
    with pytest.raises(PlanError):
        write_reports(store, doc)
