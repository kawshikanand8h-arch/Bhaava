import asyncio

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.exports import direction_sheet, export_audio, session_summary
from bhaava.ui.session_state import Studio, draft_for


def test_selected_identity_after_restore_and_tampering(case):
    s = Studio(draft_for(case))
    asyncio.run(s.render_pair(case))
    s.draft["frequency_a"] = "330"
    asyncio.run(s.render_pair(case, revise="A"))
    s.select("a", 2)
    selected = s.selected.revision
    s.restore("a", 1)
    name, audio = export_audio(selected, Fixture.capabilities)
    assert name == "bhaava-test-tone-A-v2.wav"
    assert audio == selected.take.audio and audio != s.result.pair.a.audio
    with pytest.raises(PlanError):
        export_audio(selected.model_copy(update={"take": s.result.pair.a}), Fixture.capabilities)


def test_permissions_and_redaction(case):
    s = Studio(draft_for(case))
    s.draft["emotion_a"] = "private/secret"
    asyncio.run(s.render_pair(case))
    v = s.tracks["a"].current
    caps = Fixture.capabilities
    denied = caps.model_copy(update={"allow_export": False})
    with pytest.raises(PlanError):
        export_audio(v, denied)
    with pytest.raises(PlanError):
        export_audio(v.model_copy(update={"permissions": denied}), caps)
    sheet = direction_sheet(v, denied)
    summary = session_summary(generated=2, revisions=0, hits=0, failures=0, live=0, caps=caps)
    for secret in ("private/secret", case.text, case.a[1], str(v.revision_id), caps.provider):
        assert secret not in sheet + summary
    with pytest.raises(PlanError):
        direction_sheet(v, caps.model_copy(update={"allow_sheet": False}))
