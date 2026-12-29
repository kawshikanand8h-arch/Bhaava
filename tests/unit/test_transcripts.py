import asyncio
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioTake
from bhaava.providers.fixture import Fixture
from bhaava.services.generation import generate
from bhaava.services.transcripts import Review, TranscriptService, TranscriptionConfig, align


def test_negation_and_review():
    diff = align("I did not approve the request.", "I did approve the request.")
    assert diff.counts == {"deletion": 1, "substitution": 0, "insertion": 0}
    assert diff.wer == pytest.approx(1/6)
    assert len(diff.reference_words) == 6 and diff.edits[2].expected == "not"
    assert diff.edits[2].sensitive and diff.original.endswith(".")
    assert not align("No 13", "No 13").edits[0].sensitive
    assert align("No 13", "No 30").edits[1].sensitive
    assert Review.ASR != Review.CONFIRMED


def test_unicode_mixed_script_and_whitespace():
    diff = align("നമ്മുടെ  PROJECT\tselect ആയി.", "നമ്മുടെ project select ആയി!")
    assert diff.wer == 0 and diff.original != diff.transcript
    assert align("കൊ", "ക\u0d46\u0d3e").wer == 0
    assert align("നീ", "നി").wer == 1
    assert align("project ആയി", "പ്രോജക്ട് ആയി").counts["substitution"] == 1
    assert align("ID 1.25", "id 125", fold_case=False).wer == 1
    assert align(".5", "5").wer == 1
    assert align("വേണ്ട", "").edits[0].sensitive


def test_boundaries_and_unclipped_rate():
    assert align("", "new").wer is None and align("", "").wer is None
    assert align("two words", "").counts["deletion"] == 2
    diff = align("hello", "well hello my friend")
    assert diff.wer == 3 and diff.counts["insertion"] == 3
    assert [e.heard for e in diff.edits if e.kind == "insertion"] == ["well", "my", "friend"]
    with pytest.raises(PlanError):
        align("a " * 1200, "b " * 1200)


def test_mock_sdk_cache_failure_and_isolation(case):
    service = TranscriptService()
    take = asyncio.run(generate(case, Fixture(), Settings())).pair.a
    caps = Fixture.capabilities
    cfg = TranscriptionConfig(language_code="en-IN")
    client = Mock()
    method = client.speech_to_text.transcribe
    opts = dict(client=client, key=SecretStr("mock"))
    with pytest.raises(PlanError):
        service.check(take, caps, cfg, **opts)
    method.assert_not_called()
    # Synthetic transport metadata, never real speech or study data.
    caps = caps.model_copy(update=dict(provider="mock", source="live", allow_transcription=True))
    meta = take.metadata.model_copy(update=dict(provider="mock", source="live"))
    fake = AudioTake(metadata=meta, audio=take.audio)
    with pytest.raises(PlanError):
        service.check(fake, caps, cfg)
    method.side_effect = TimeoutError("secret")
    with pytest.raises(PlanError, match="still playable"):
        service.check(fake, caps, cfg, **opts)
    assert not service.cache
    method.side_effect = None
    method.return_value.transcript = "You made it."
    assert service.check(fake, caps, cfg, **opts).wer == 0
    assert method.call_args.kwargs["mode"] == "verbatim"
    assert service.check(fake, caps, cfg).wer == 0 and service.hits == 1
    service.check(fake, caps, TranscriptionConfig(language_code="unknown"), **opts)
    assert method.call_count == 3
