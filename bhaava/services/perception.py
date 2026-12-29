"""Descriptive statistics for frozen, paired judgments only."""
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import median
from uuid import uuid4

from bhaava.core.exceptions import PlanError
from bhaava.services.listening import Cohort, Prompt
from bhaava.utils.audio import validate_wav


def ratings(values):
    return {"n": len(values), "median": median(values) if values else None}


@dataclass
class Judgments:
    correct: int = 0
    incorrect: int = 0
    unsure: int = 0
    skipped: int = 0
    missing: int = 0
    confident_wrong: int = 0
    people: set = field(default_factory=set)
    clips: set = field(default_factory=set)
    cases: set = field(default_factory=set)
    confidence: list = field(default_factory=list)
    naturalness: dict = field(default_factory=lambda: defaultdict(list))
    choices: dict = field(default_factory=lambda: defaultdict(Counter))

    @property
    def completed(self):
        return self.correct + self.incorrect + self.unsure

    @property
    def rate(self):
        return self.correct / self.completed if self.completed else None

    def add(self, code, trial, response):
        if response is None:
            self.missing += 1
            return
        if response.choice == "Skip":
            self.skipped += 1
            return
        self.people.add(code)
        self.cases.add(trial.item.case.id)
        pair = trial.item.pair
        clips = (str(pair.a.metadata.take_id), str(pair.b.metadata.take_id))
        self.clips.update(clips)
        for index, score in zip(trial.order, (response.naturalness_1, response.naturalness_2)):
            if score is not None:
                self.naturalness[clips[index]].append(score)
        if response.confidence is not None:
            self.confidence.append(response.confidence)
        target = trial.label(trial.target)
        if response.choice == "Can't tell":
            self.unsure += 1
            self.choices[target]["unsure"] += 1
        elif response.choice == trial.answer:
            self.correct += 1
            self.choices[target]["correct"] += 1
        else:
            self.incorrect += 1
            self.confident_wrong += int(response.confidence in (4, 5))
            self.choices[target]["other performance"] += 1

    def describe(self):
        return dict(correct=self.correct, incorrect=self.incorrect, unsure=self.unsure,
                    skipped=self.skipped, missing=self.missing, completed=self.completed,
                    listeners=len(self.people), clips=len(self.clips), cases=len(self.cases),
                    confidence=ratings(self.confidence), distribution=dict(Counter(self.confidence)),
                    confident_wrong=self.confident_wrong,
                    naturalness=ratings([r for group in self.naturalness.values() for r in group]),
                    per_clip={k: ratings(self.naturalness[k]) for k in sorted(self.clips)},
                    disagreement=any(c["correct"] and c["other performance"] for c in self.choices.values()),
                    target_choices={k: dict(c) for k, c in self.choices.items()})


def score(sessions, frozen):
    """Only first eligible response per anonymous code and case; unsubmitted rounds are missing."""
    sessions = [s for s in sessions if not s.simulation]
    exposed = {(s.code, t.item.case.id) for s in sessions if s.cohort == Cohort.PILOT
               for t in s.trials[:len(s.responses)+1]}
    eligible = {}
    for session in sessions:
        if session.cohort != Cohort.MAIN or not session.study:
            continue
        for i, trial in enumerate(session.trials):
            item = trial.item
            key = session.code, item.case.id
            if (key in exposed or item.caps.source != "live" or item != frozen.get(item.case.id)
                    or not item.caps.allow_listeners):
                continue
            item.check(False)
            response = session.responses[i] if i < len(session.responses) else None
            if key not in eligible or eligible[key][1] is None:
                eligible[key] = trial, response
    overall, cases, languages = Judgments(), defaultdict(Judgments), defaultdict(Judgments)
    for (code, cid), (trial, response) in eligible.items():
        for group in (overall, cases[cid], languages[trial.item.case.bucket]):
            group.add(code, trial, response)
    return overall, dict(cases), dict(languages)


class PreferenceRound:
    cohort = Cohort.PREFERENCE
    options = ("Clip 1", "Clip 2", "Tie", "Unsure", "Skip")

    def __init__(self, original, revision, *, simulation, rng=None, participant=None):
        a, b = original.take.metadata, revision.take.metadata
        if (revision.parent_id != original.revision_id or a.case_id != b.case_id or a.take != b.take
                or a.request.dialogue != b.request.dialogue or a.request.voice != b.request.voice
                or a.provider != b.provider or original.direction.intention != revision.direction.intention
                or original.digest == revision.digest):
            raise PlanError("Choose distinct parent and child recordings with the same target.")
        self.versions = original, revision
        for v in self.versions:
            caps, meta = v.permissions, v.take.metadata
            if (caps.unavailable_reason or not caps.allow_playback or not caps.allow_listeners
                    or caps.source != ("fixture" if simulation else "live")
                    or caps.source != meta.source or caps.provider != meta.provider):
                raise PlanError("Preference playback unavailable.")
            validate_wav(v.take.audio)
        self.code = participant or uuid4().hex[:12]
        self.simulation = simulation
        self.order = (rng or random.SystemRandom()).choice(((0, 1), (1, 0)))
        self.outcome = None

    def prompt(self):
        question = ("Which test tone do you prefer?" if self.simulation else
                    "Which version better communicates the intended emotion?")
        return Prompt(question, tuple(self.versions[i].take.audio for i in self.order), self.options)

    def submit(self, choice):
        if self.outcome or choice not in self.options:
            raise PlanError("Choose once.")
        self.outcome = (("Original", "Revision")[self.order[self.options.index(choice)]]
                        if choice in self.options[:2] else choice)


def preferences(rounds, *, simulation=False):
    counts = dict.fromkeys(("Original", "Revision", "Tie", "Unsure", "Skip"), 0)
    seen = set()
    for r in rounds:
        key = (r.code, *(v.revision_id for v in r.versions))
        if r.simulation == simulation and r.outcome and key not in seen:
            seen.add(key)
            counts[r.outcome] += 1
    return counts
