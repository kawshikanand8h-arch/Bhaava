import asyncio

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.cache import AudioCache
from bhaava.services.projects import Projects
from bhaava.ui.session_state import Studio, draft_for


def test_reopened_demo_uses_restored_audio_and_preserves_keeper(tmp_path, case):
    state = Studio(draft_for(case), root=tmp_path, cache=AudioCache(tmp_path))
    asyncio.run(state.render_pair(case))
    first = state.result.pair
    state.draft["frequency_a"] = "550"
    asyncio.run(state.render_pair(case, revise="A"))
    state.select("a", 2)
    state.restore("a", 1)
    assert state.demo_pair().pair == first and state.selected.revision.take != first.a
    store = Projects(tmp_path)
    doc = store.save(state, "Rehearsal")
    reopened = store.open(doc.project_id)
    assert reopened.demo_pair().pair == first and reopened.selected == state.selected
    reopened.restore("a", 2)
    store.save(reopened, "Rehearsal")
    with pytest.raises(PlanError, match="another session"):
        store.save(state, "Stale")
    assert store.open(doc.project_id).tracks["a"].active == 2


def test_network_failure_and_retry_without_replacing_good_take(tmp_path, case, monkeypatch):
    s = Studio(draft_for(case), root=tmp_path, cache=AudioCache(tmp_path))
    original = Fixture.synthesize
    calls = []

    async def disconnect(self, request, key):
        calls.append(request.direction.value)
        if len(calls) == 2:
            raise ConnectionError("private transport detail")
        return await original(self, request, key)

    monkeypatch.setattr(Fixture, "synthesize", disconnect)
    asyncio.run(s.render_pair(case))
    successful = s.result.pair.a
    assert s.result.pair.b.metadata.error == "provider failure"
    with pytest.raises(PlanError, match="incomplete"):
        Projects(tmp_path).save(s, "Partial")
    asyncio.run(s.render_pair(case, retry="B"))
    assert s.result.pair.a == successful and calls == ["440", "660", "660"]
    assert s.result.pair.b.audio and s.failures == 1


def test_world_readable_cache_is_rejected(tmp_path, case):
    s = Studio(draft_for(case), root=tmp_path, cache=AudioCache(tmp_path))
    asyncio.run(s.render_pair(case))
    meta = s.result.pair.a.metadata
    (tmp_path / "audio" / f"{meta.audio_ref}.wav").chmod(0o644)
    assert s.cache.lookup(Fixture.capabilities, meta.request) is None
