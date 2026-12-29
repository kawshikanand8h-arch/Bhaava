import asyncio

import pytest
from pydantic import ValidationError

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.cache import AudioCache
from bhaava.services.revisions import RevisionComparison
from bhaava.ui.session_state import Studio, draft_for


def test_branch_restore_and_frozen_pair(case, tmp_path, monkeypatch):
    s = Studio(draft_for(case), root=tmp_path)
    asyncio.run(s.render_pair(case))
    baseline = s.tracks["a"].current
    other = s.result.pair.b
    with pytest.raises(ValidationError):
        baseline.number = 4
    s.draft["frequency_a"] = "550"
    asyncio.run(s.render_pair(case, revise="A"))
    child = s.tracks["a"].current
    assert child.parent_id == baseline.revision_id and child.changed == ("setting",)
    assert s.result.pair.b is other and s.fixtures == 3
    s.select("a", 2)
    s.restore("a", 1)
    assert s.fixtures == 3 and s.result.pair.a is baseline.take
    s.draft["frequency_a"] = "880"
    asyncio.run(s.render_pair(case, revise="A"))
    h = s.tracks["a"]
    assert h.active == 3 and h.current.parent_id == baseline.revision_id
    assert h.current.original_take_id == baseline.take.metadata.take_id
    assert RevisionComparison.between(h, 2, 3).before == child
    assert s.selected.revision == child and s.frozen["EN01"].pair.a is baseline.take
    assert not list(tmp_path.iterdir())
    s.draft["frequency_a"] = "550"
    asyncio.run(s.render_pair(case, revise="A"))
    assert s.fixtures == 4 and s.hits == 1 and s.tracks["a"].current.cache_hit


def test_failure_preserves_history_and_selection(case, monkeypatch):
    s = Studio(draft_for(case))
    asyncio.run(s.render_pair(case))
    s.select("b", 1)
    before = (s.tracks.copy(), s.selected, s.result)

    async def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(Fixture, "synthesize", fail)
    s.draft["frequency_b"] = "880"
    with pytest.raises(PlanError, match="preserved"):
        asyncio.run(s.render_pair(case, revise="B"))
    assert before == (s.tracks, s.selected, s.result)
    assert s.failures == 1
    s.draft["dialogue"] += "!"
    with pytest.raises(PlanError):
        asyncio.run(s.render_pair(case, revise="B"))


def test_permission_denial_and_no_reference_regeneration(case, tmp_path, monkeypatch):
    s = Studio(draft_for(case), cache=AudioCache(tmp_path))
    caps = Fixture.capabilities.model_copy(update={"allow_storage": False})
    monkeypatch.setattr(Fixture, "capabilities", caps)
    asyncio.run(s.render_pair(case))
    s.cache.memory.clear()
    s.draft["frequency_b"] = "330"
    asyncio.run(s.render_pair(case, revise="B"))
    assert s.fixtures == 3 and not s.tracks["b"].current.permissions.allow_storage
    assert not list(tmp_path.iterdir())
