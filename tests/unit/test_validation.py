import json

import pytest
from pydantic import ValidationError

from bhaava.core.config import ROOT, Settings
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.core.schemas import VoiceDirection
from bhaava.providers.fixture import Fixture
from bhaava.services.validation import load_cases, plan
from bhaava.utils.audio import tone, validate_wav


def test_bank():
    cases = load_cases()
    assert set(cases) == {f"{p}0{i}" for p in ("EN", "ML", "MX") for i in range(1, 5)}
    assert cases["ML01"].text == "നീ വന്നല്ലോ."
    assert cases["MX01"].text == "നമ്മുടെ project select ആയി."
    for case in cases.values():
        a, b = plan(case, Fixture())
        assert a.dialogue == b.dialogue and a.voice == b.voice
        assert a.dialogue.text == case.text and a.direction != b.direction
        assert type(a).model_validate_json(a.model_dump_json()) == a
        assert all(s.description not in a.model_dump_json() for s in case.scenes)


@pytest.mark.parametrize("change", [{"id": "ML02"}, {"bucket": "Indian English"},
                                    {"text": " "}, {"a": ["Relieved"]}, {"id": "XY01"}])
def test_corrupt_bank(tmp_path, change):
    bank = json.loads((ROOT / "Bhaava-cases.json").read_text())
    bank["cases"][0].update(change)
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(bank))
    with pytest.raises(ValueError):
        load_cases(path)


@pytest.mark.parametrize("field,value", [
    ("timeout_seconds", 0), ("timeout_seconds", float("nan")), ("call_budget", 3),
    ("call_budget", -1), ("call_budget", True), ("unknown", 1),
])
def test_invalid_settings(field, value):
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def test_locked_requests(case):
    a, b = plan(case, Fixture())
    assert a.dialogue.text == "You made it."
    with pytest.raises(ValidationError):
        a.dialogue.text = "You made it!"
    with pytest.raises(ValidationError):
        b.voice.speaker = "other"
    for change in ({"speaker": "other"}, {"model_version": "unknown"}, {"language": "Malayalam"}):
        with pytest.raises(PlanError):
            plan(case, Fixture(), a.voice.model_copy(update=change))


def test_unknown_control(case, monkeypatch):
    provider = Fixture()
    monkeypatch.setattr(provider, "resolve", lambda *_: VoiceDirection(control="other", value="1"))
    with pytest.raises(PlanError, match="Unsupported"):
        plan(case, provider)


def test_audio():
    valid = tone(440)
    validate_wav(valid)
    for data in (None, b"", b"fake" * 30, valid[:-2], tone(0), b"nope" + valid[4:]):
        with pytest.raises(InvalidAudio):
            validate_wav(data)
