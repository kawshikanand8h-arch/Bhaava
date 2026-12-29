import asyncio
import json
import random

import pytest

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioPair
from bhaava.providers.fixture import Fixture
from bhaava.services.generation import generate
from bhaava.services.listening import Cohort, ListeningSession, Response, Stimulus
from bhaava.services.perception import PreferenceRound, preferences, score
from bhaava.services.validation import load_cases
from bhaava.ui.session_state import Studio, draft_for


def mock_item(case):
    pair = asyncio.run(generate(case, Fixture(), Settings())).pair
    fields = dict(provider="isolated-test-double", source="live")
    def mock(take):
        return take.model_copy(update={"metadata": take.metadata.model_copy(update=fields)})
    return Stimulus(case, AudioPair(a=mock(pair.a), b=mock(pair.b)),
                    Fixture.capabilities.model_copy(update=fields))


def session(items, seed=2, cohort=Cohort.MAIN, participant=None):
    return ListeningSession(items, study=True, simulation=False, cohort=cohort,
                            rng=random.Random(seed), participant=participant)


def test_mandatory_denominator_and_ratings():
    frozen = {c.id: mock_item(c) for c in list(load_cases().values())[:6]}
    s = session(list(frozen.values()))
    for i, trial in enumerate(s.trials):
        wrong = "Clip 2" if trial.answer == "Clip 1" else "Clip 1"
        choice = trial.answer if i < 3 else [wrong, "Can't tell", "Skip"][i-3]
        s.submit(i, Response(choice, [1, 2, 4, 5, None, None][i], 2, 5))
    overall, cases, langs = score([s, s], frozen)
    assert overall.rate == .6 and overall.completed == 5 and overall.correct == 3
    assert overall.skipped == overall.unsure == overall.incorrect == 1
    assert overall.describe()["confidence"] == {"n": 4, "median": 3}
    assert overall.describe()["naturalness"] == {"n": 10, "median": 3.5}
    assert overall.confident_wrong == 1 and len(overall.people) == 1
    assert len(cases) == 6 and sum(x.completed for x in langs.values()) == 5


def test_pilot_exclusion_missing_and_reversed_mapping(case):
    item = mock_item(case)
    frozen = {case.id: item}
    s = next(s for i in range(20) if (s := session([item], i)).trials[0].order == (1, 0))
    assert score([s], frozen)[0].missing == 1
    s.submit(0, Response(s.trials[0].answer, None, 4))
    stats = score([s], frozen)[0].describe()
    assert stats["per_clip"][str(item.pair.b.metadata.take_id)] == {"n": 1, "median": 4}
    assert stats["confidence"]["median"] is None
    pilot = session([item], cohort=Cohort.PILOT, participant=s.code)
    assert score([s, pilot], frozen)[0].rate is None
    assert score([], frozen)[0].rate is None and score([s], {})[0].rate is None
    for cohort in (Cohort.CREATOR, Cohort.JUDGE):
        other = session([item], cohort=cohort)
        other.submit(0, Response("Clip 1"))
        assert score([other], frozen)[0].rate is None


def test_preference_order_and_isolation(case):
    studio = Studio(draft_for(case))
    asyncio.run(studio.render_pair(case))
    studio.draft["frequency_a"] = "550"
    asyncio.run(studio.render_pair(case, revise="A"))
    a, b = studio.tracks["a"].versions
    rounds = []
    for seed in range(10):
        trial = PreferenceRound(a, b, simulation=True, rng=random.Random(seed))
        assert trial.prompt().clips[trial.order.index(1)] == b.take.audio
        trial.submit(f"Clip {trial.order.index(1)+1}")
        rounds.append(trial)
    assert len({r.order for r in rounds}) == 2
    assert preferences(rounds*2, simulation=True)["Revision"] == 10
    assert not sum(preferences(rounds).values())
    with pytest.raises(PlanError):
        PreferenceRound(a, b, simulation=False)
    with pytest.raises(PlanError):
        trial.submit("Skip")


def test_mapping_and_response_are_private_and_separate(tmp_path, case):
    item = mock_item(case)
    s = ListeningSession([item], study=True, simulation=False, cohort=Cohort.MAIN, root=tmp_path)
    s.submit(0, Response("Clip 1"))
    record = json.loads(next((tmp_path / "listening").glob("*.json")).read_text())
    assert not {"answer", "order"} & record.keys()
    mapping = tmp_path / "listening-mappings" / f"{record['mapping']}.json"
    assert json.loads(mapping.read_text())["answer"] == s.trials[0].answer
    assert not mapping.stat().st_mode & 0o077
