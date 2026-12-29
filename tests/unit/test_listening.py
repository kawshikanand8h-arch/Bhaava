import asyncio
import json
import random
from dataclasses import replace

import pytest

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.generation import generate
from bhaava.services.listening import ListeningSession, Response, Stimulus
from bhaava.services.validation import load_cases


@pytest.fixture
def items():
    cases = load_cases()
    return [Stimulus(c, asyncio.run(generate(c, Fixture(), Settings())).pair, Fixture.capabilities)
            for c in (cases["EN01"], cases["ML01"])]


def study(items, seed=3, root=None):
    return ListeningSession(items, study=True, simulation=True, rng=random.Random(seed), root=root)


def test_separate_randomization_and_mapping(items):
    trials = [study(items, seed).trials[0] for seed in range(100)]
    assert len({(t.item.case.id, t.order, t.target, t.options) for t in trials}) == 16
    for trial in trials:
        prompt = trial.prompt()
        assert prompt == trial.prompt()
        assert set(vars(prompt)) == {"clips", "question", "options"}
        assert trial.item.case.text not in prompt.question
        assert prompt.clips[trial.order.index(0)] == trial.item.pair.a.audio
        assert trial.answer == ("Clip 1" if trial.order[0] == trial.target else "Clip 2")


def test_locked_and_delayed(items, tmp_path):
    s = study(items, root=tmp_path)
    assert not list(tmp_path.iterdir())
    s.submit(0, Response("Can't tell"))
    with pytest.raises(PlanError):
        s.reveal()
    with pytest.raises(PlanError):
        s.submit(0, Response("Clip 1"))
    with pytest.raises(PlanError):
        s.submit(1, Response("Clip 1", 6))
    s.submit(1, Response("Skip", 3))
    assert len(s.reveal()) == 2 and s.responses[1].confidence is None
    assert study(items).code != s.code
    records = list((tmp_path / "simulation").glob("*.json"))
    assert len(records) == 2 and not (tmp_path / "listening").exists()
    for path in records:
        record = json.loads(path.read_bytes())
        assert record["simulation"] and record["response"]["naturalness_1"] is None
        assert "order" not in record and not path.stat().st_mode & 0o077


def test_permissions_and_fixture_isolation(items, tmp_path):
    with pytest.raises(PlanError):
        ListeningSession(items, study=True, simulation=False)
    with pytest.raises(PlanError):
        study([items[0], items[0]])
    caps = items[0].caps
    for name in ("allow_listeners", "allow_playback"):
        with pytest.raises(PlanError):
            study([replace(items[0], caps=caps.model_copy(update={name: False}))])
    item = replace(items[0], caps=caps.model_copy(update={"allow_storage": False}))
    s = study([item], root=tmp_path)
    s.submit(0, Response("Clip 1", 4, None, 5))
    assert not list(tmp_path.iterdir()) and s.responses[0].naturalness_2 == 5


def test_simulation_cannot_be_reclassified(items):
    # Renaming the provider capability alone must never promote fixture records.
    item = items[0]
    spoof = replace(item, caps=item.caps.model_copy(update={"source": "live"}))
    with pytest.raises(PlanError, match="separate"):
        ListeningSession([spoof], study=True, simulation=False)


def test_demo_uses_latest_pair_and_rejects_extra_answers(items):
    session = ListeningSession(items, study=False, simulation=True, rng=random.Random(7))
    assert len(session.trials) == 1 and session.trials[0].item == items[-1]
    with pytest.raises(PlanError):
        session.submit(0, Response("Skip"))
    session.submit(0, Response("Clip 2"))
    with pytest.raises(PlanError):
        session.submit(0, Response("Clip 1"))
    assert session.reveal()[0][2] == "Clip 2"
