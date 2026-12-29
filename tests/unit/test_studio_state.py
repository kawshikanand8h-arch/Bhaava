import asyncio

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.ui.session_state import Studio, draft_for


def test_partial_retry_statistics(case, monkeypatch, tmp_path):
    state = Studio(draft_for(case), root=tmp_path)
    original = Fixture.synthesize

    async def fail_second(self, request, key):
        if request.direction.value == "660":
            raise TimeoutError
        return await original(self, request, key)

    monkeypatch.setattr(Fixture, "synthesize", fail_second)
    asyncio.run(state.render_pair(case))
    assert not state.playlist and state.failures == 1
    monkeypatch.setattr(Fixture, "synthesize", original)
    asyncio.run(state.render_pair(case, "B"))
    assert state.failures == 1 and state.fixtures == 2 and state.hits == 0
    assert len(state.playlist) == 1 and len(state.latency) == 2
    assert not list(tmp_path.iterdir())


def test_notes_do_not_change_audio(case):
    state = Studio(draft_for(case))
    asyncio.run(state.render_pair(case))
    state.draft.update(context_a="Different setting", emotion_a="Different intention")
    assert state.dirty
    asyncio.run(state.render_pair(case))
    assert state.hits == 2 and state.fixtures == 2 and not state.dirty
    assert len(state.playlist) == 1
    state.provider = "Sarvam's latest TTS model"
    with pytest.raises(PlanError):
        asyncio.run(state.render_pair(case))
    assert state.attempts == 0
