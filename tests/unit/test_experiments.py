import asyncio

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.evaluate import preview
from bhaava.providers.fixture import Fixture
from bhaava.services.experiments import PRIMARY, ExperimentConfiguration, ExperimentStore, freeze, new_run


def test_plan_and_budget(tmp_path, capsys):
    cfg = ExperimentConfiguration(budget=1)
    doc = new_run(cfg)
    store = ExperimentStore(tmp_path)
    assert doc.run.cases == freeze(cfg)
    assert tuple(c.case.id for c in doc.run.cases) == PRIMARY
    assert len(freeze(ExperimentConfiguration(extended=True))) == 12
    preview(store, doc)
    assert "requests: 1." in capsys.readouterr().out and not list(tmp_path.iterdir())
    result = asyncio.run(store.execute(doc))
    assert result.summary().requests == 1 and result.summary().missing == 11
    assert asyncio.run(store.execute(store.load(doc.run.experiment_id))) == result
    with pytest.raises(PlanError):
        store.checkpoint(doc)
    with pytest.raises(ValueError):
        ExperimentConfiguration(investigation_budget=5)


def test_cache_and_investigation_isolation(tmp_path):
    store = ExperimentStore(tmp_path)
    cfg = ExperimentConfiguration(investigation_budget=1)
    run = asyncio.run(store.execute(new_run(cfg)))
    assert run.summary().successful == 12
    repeat = asyncio.run(store.execute(new_run(cfg)))
    assert repeat.summary().hits == 12 and repeat.summary().median_ms is None
    assert not (tmp_path / "cache").exists()
    follow = asyncio.run(store.execute(run, investigation=("MX01", "A", "550")))
    assert follow.summary() == run.summary() and follow.summary(True).requests == 1
    assert follow.result.attempts[-1].parent == run.result.first(("MX01", "A", "440")).revision_id
    assert asyncio.run(store.execute(follow, investigation=("MX01", "A", "330"))) == follow


def test_failed_attempt_survives_explicit_retry(tmp_path, monkeypatch):
    store = ExperimentStore(tmp_path)
    original = Fixture.synthesize
    async def fail(self, request, key):
        if request.dialogue.text == "You made it." and request.direction.value == "440":
            raise TimeoutError
        return await original(self, request, key)
    monkeypatch.setattr(Fixture, "synthesize", fail)
    doc = asyncio.run(store.execute(new_run(ExperimentConfiguration(budget=13))))
    assert doc.summary().successful == 11 and doc.result.attempts[0].metadata.error
    monkeypatch.setattr(Fixture, "synthesize", original)
    assert asyncio.run(store.execute(doc)) == doc
    fixed = asyncio.run(store.execute(doc, retry_failures=True))
    assert fixed.summary().requests == 13 and fixed.summary().missing == 0
    assert fixed.result.attempts[:12] == doc.result.attempts
