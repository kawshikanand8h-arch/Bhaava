"""Freeze the stimuli once. Only public prompts go to the listening screen."""
import json
import random
import re
from enum import StrEnum
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioPair, Case, ProviderCapabilities
from bhaava.services.audio_storage import private_dir, write_private
from bhaava.utils.audio import validate_wav


class Cohort(StrEnum):
    SIMULATION = "offline simulation"
    CREATOR = "creator observation"
    PILOT = "pilot"
    MAIN = "main evaluation"
    PREFERENCE = "revision preference"
    JUDGE = "judge demonstration"


@dataclass(frozen=True)
class Stimulus:
    case: Case
    pair: AudioPair
    caps: ProviderCapabilities

    @property
    def revision(self):
        return f"{self.pair.a.metadata.take_id}_{self.pair.b.metadata.take_id}"

    def check(self, simulation: bool):
        if self.caps.unavailable_reason or not self.caps.allow_playback or not self.caps.allow_listeners:
            raise PlanError("Listener playback is not permitted.")
        for take in (self.pair.a, self.pair.b):
            meta = take.metadata
            if (meta.source != self.caps.source or meta.provider != self.caps.provider
                    or (meta.source == "fixture") != simulation):
                raise PlanError("Test tones and speech must stay separate.")
            if (not take.audio or meta.case_id != self.case.id or meta.request.dialogue.text != self.case.text
                    or meta.request.dialogue.language != self.case.bucket):
                raise PlanError("A complete matching pair is required.")
            validate_wav(take.audio)


@dataclass(frozen=True)
class Prompt:
    question: str
    clips: tuple[bytes, bytes]
    options: tuple[str, ...]


@dataclass(frozen=True)
class Response:
    choice: str
    confidence: int | None = None
    naturalness_1: int | None = None
    naturalness_2: int | None = None


@dataclass(frozen=True)
class Trial:
    item: Stimulus
    order: tuple[int, int]
    target: int
    options: tuple[str, ...]

    @property
    def answer(self):
        return f"Clip {self.order.index(self.target) + 1}"

    def label(self, index: int) -> str:
        if self.item.caps.source == "fixture":
            a, b = self.item.pair.a, self.item.pair.b
            values = [int(t.metadata.request.direction.value) for t in (a, b)]
            return "higher" if values[index] == max(values) else "lower"
        return self.item.case.scenes[index].intention

    def prompt(self) -> Prompt:
        pair = self.item.pair
        clips = (pair.a.audio, pair.b.audio)
        return Prompt(f"Which clip sounds {self.label(self.target)}?",
                      (clips[self.order[0]], clips[self.order[1]]), self.options)


class ListeningSession:
    def __init__(self, items: list[Stimulus], *, study: bool, simulation: bool,
                 root: Path | None = None, rng=None, cohort=None, participant=None):
        if not items or len({i.revision for i in items}) != len(items):
            raise PlanError("Choose distinct, complete pairs.")
        rng = rng or random.SystemRandom()
        self.study, self.simulation = study, simulation
        self.cohort = Cohort(cohort or (Cohort.SIMULATION if simulation else Cohort.JUDGE))
        if ((self.cohort == Cohort.SIMULATION) != simulation or self.cohort == Cohort.PREFERENCE
                or (self.cohort == Cohort.MAIN and not study)):
            raise PlanError("Invalid study cohort.")
        self.code = participant or uuid4().hex[:12]
        if not re.fullmatch("[a-f0-9]{12}", self.code):
            raise PlanError("Invalid anonymous code.")
        self.root = root if all(i.caps.allow_storage for i in items) else None
        self.trials: list[Trial] = []
        self.responses: list[Response] = []
        selected = list(items) if study else [items[-1]]
        rng.shuffle(selected)
        for item in selected:
            item.check(simulation)
            order = rng.choice(((0, 1), (1, 0)))
            options = ["Clip 1", "Clip 2"]
            rng.shuffle(options)
            self.trials.append(Trial(item, order, rng.randrange(2), (*options, "Can't tell")))

    @property
    def done(self):
        return len(self.responses) == len(self.trials)

    def submit(self, index: int, response: Response):
        if self.done or index != len(self.responses):
            raise PlanError("This response is locked.")
        trial = self.trials[index]
        if response.choice not in trial.options and not (self.study and response.choice == "Skip"):
            raise PlanError("Choose a clip or Can't tell.")
        ratings = (response.confidence, response.naturalness_1, response.naturalness_2)
        if any(r is not None and (type(r) is not int or not 1 <= r <= 5) for r in ratings):
            raise PlanError("Ratings must be from 1 to 5.")
        if response.choice == "Skip":
            response = Response("Skip")
        if self.root:
            directory = self.root / ("simulation" if self.simulation else "listening")
            private_dir(self.root)
            private_dir(directory)
            record = dict(participant=self.code, simulation=self.simulation, study=self.study,
                          round=index + 1, case=trial.item.case.id, revision=trial.item.revision,
                          target=trial.label(trial.target), response=asdict(response))
            if self.simulation:
                write_private(directory / f"{self.code}-{index}.json", json.dumps(record).encode())
            else:
                mappings = self.root / "listening-mappings"
                private_dir(mappings)
                mapping = uuid4().hex
                record.update(cohort=self.cohort, mapping=mapping)
                key = dict(order=trial.order, answer=trial.answer, revision=trial.item.revision)
                write_private(mappings / f"{mapping}.json", json.dumps(key).encode())
                # A repeated main submission cannot overwrite or supplement the first choice.
                suffix = trial.item.case.id if self.cohort == Cohort.MAIN else mapping
                write_private(directory / f"{self.code}-{self.cohort.name}-{suffix}.json",
                              json.dumps(record).encode())
        self.responses.append(response)

    def reveal(self):
        if not self.done:
            raise PlanError("Finish the session before revealing answers.")
        return [(trial.answer, trial.label(trial.target), response.choice)
                for trial, response in zip(self.trials, self.responses, strict=True)]
