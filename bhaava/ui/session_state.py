from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from bhaava.core.config import ROOT, Settings
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioPair, Case, GenerationResult
from bhaava.providers.fixture import Fixture
from bhaava.services.cache import AudioCache
from bhaava.services.acoustics import AcousticCache
from bhaava.services.directions import CreativeDirection, DirectionService, Suggestions
from bhaava.services.generation import generate
from bhaava.services.listening import ListeningSession, Stimulus
from bhaava.services.perception import PreferenceRound
from bhaava.services.revisions import RevisionHistory, SelectedTake
from bhaava.services.transcripts import TranscriptService


def draft_for(case: Case) -> dict:
    return dict(example=case.id, language=case.bucket, dialogue=case.text,
                emotion_a=case.a[0], context_a=case.a[1], emotion_b=case.b[0],
                context_b=case.b[1], frequency_a="440", frequency_b="660")


def case_from(draft: dict, original: Case | None) -> Case:
    fields = dict(bucket=draft["language"], text=draft["dialogue"],
                  a=(draft["emotion_a"], draft["context_a"]),
                  b=(draft["emotion_b"], draft["context_b"]))
    case = Case(id="CUSTOM", **fields)
    if original and case.model_copy(update={"id": original.id}) == original:
        return original
    return case


@dataclass
class Studio:
    draft: dict
    provider: str = "Offline tones"
    root: Path = ROOT / "data"
    cache: AudioCache = field(default_factory=AudioCache)
    saved_draft: dict | None = None
    result: GenerationResult | None = None
    playlist: dict[str, Stimulus] = field(default_factory=dict)
    session: ListeningSession | None = None
    completed: list[ListeningSession] = field(default_factory=list)
    latency: list[float] = field(default_factory=list)
    hits: int = 0
    failures: int = 0
    attempts: int = 0
    fixtures: int = 0
    histories: dict[tuple, dict[str, RevisionHistory]] = field(default_factory=dict)
    keepers: dict[tuple, SelectedTake] = field(default_factory=dict)
    active_key: tuple | None = None
    frozen: dict[str, Stimulus] = field(default_factory=dict)
    director: DirectionService = field(default_factory=DirectionService)
    notes: Suggestions | None = None
    notes_context: tuple | None = None
    accepted: dict[str, CreativeDirection] = field(default_factory=dict)
    manual: dict[str, str] = field(default_factory=dict)
    dismissed: set[str] = field(default_factory=set)
    edit_id: int = 0
    transcripts: TranscriptService = field(default_factory=TranscriptService)
    practice: dict = field(default_factory=dict)
    practice_reviews: dict = field(default_factory=dict)
    project_id: UUID | None = None
    project_name: str = ""
    project_modified: str = ""
    experiment_ids: tuple[UUID, ...] = ()
    recovery_warning: str = ""
    acoustics: AcousticCache = field(default_factory=AcousticCache)
    preference: PreferenceRound | None = None
    preferences: list[PreferenceRound] = field(default_factory=list)

    def clear_notes(self):
        self.notes = None
        self.accepted.clear()
        self.manual.clear()
        self.dismissed.clear()

    def sync_notes(self):
        context = (self.draft["dialogue"], (self.draft["context_a"], self.draft["context_b"]))
        if self.notes_context != context:
            self.clear_notes()
            self.notes_context = context
        for slot, note in list(self.accepted.items()):
            if self.draft[f"emotion_{slot}"] != note.emotion:
                self.accepted.pop(slot)
                self.manual.pop(slot, None)
                self.dismissed.add(slot)

    @property
    def tracks(self):
        return self.histories.get(self.active_key, {})

    @property
    def selected(self):
        return self.keepers.get(self.active_key)

    def select(self, slot, number):
        self.keepers[self.active_key] = SelectedTake(slot=slot, revision=self.tracks[slot].get(number))

    def demo_pair(self):
        """Always present the pair on the players, including after a restoration."""
        if not self.tracks:
            raise PlanError("Generate a complete pair first.")
        a, b = (self.tracks[s].current.direction for s in "ab")
        if a.setting == b.setting:
            raise PlanError("Choose different frequencies for the blind comparison.")
        pair = self.result.pair
        meta = pair.a.metadata
        script = meta.request.dialogue
        case = Case(id=meta.case_id, bucket=script.language, text=script.text,
                    a=(a.intention, a.scene), b=(b.intention, b.scene))
        return Stimulus(case, pair, Fixture.capabilities)

    def activate(self, key):
        """Revisit another rendered dialogue without generating or changing its cursors."""
        tracks = self.histories[key]
        pair = AudioPair(**{s: tracks[s].current.take for s in "ab"})
        self.active_key = key
        self.result = GenerationResult(pair=pair, live_attempts=0)
        self.clear_notes()
        self.edit_id += 1
        self.draft.update(example=key[0], dialogue=key[1], language=key[2])
        for slot, history in tracks.items():
            direction = history.current.direction
            self.draft.update({f"frequency_{slot}": direction.setting.value,
                               f"emotion_{slot}": direction.intention,
                               f"context_{slot}": direction.scene})
        self.saved_draft = self.draft.copy()
        self.sync_notes()
        self.accepted = {s: h.current.direction.advisory for s, h in tracks.items()
                         if h.current.direction.advisory}

    def restore(self, slot, number):
        if self.dirty:
            raise PlanError("Resolve draft edits before restoring.")
        history = self.tracks[slot].restore(number)
        version = history.current
        other = "b" if slot == "a" else "a"
        pair = AudioPair(**{slot: version.take, other: self.tracks[other].current.take})
        self.tracks[slot] = history
        if version.direction.advisory:
            self.manual.setdefault(slot, self.draft[f"emotion_{slot}"])
            self.accepted[slot] = version.direction.advisory
            self.dismissed.discard(slot)
        else:
            self.accepted.pop(slot, None)
            self.manual.pop(slot, None)
        self.edit_id += 1
        self.draft.update({f"frequency_{slot}": version.direction.setting.value,
                           f"emotion_{slot}": version.direction.intention,
                           f"context_{slot}": version.direction.scene})
        self.saved_draft = self.draft.copy()
        context = (self.draft["dialogue"], (self.draft["context_a"], self.draft["context_b"]))
        if context != self.notes_context:
            self.notes_context = context
            self.notes = None
        self.result = GenerationResult(pair=pair, live_attempts=0)

    @property
    def dirty(self):
        return self.saved_draft != self.draft

    async def render_pair(self, original: Case | None, retry: str | None = None,
                          revise: str | None = None):
        if self.provider != "Offline tones":
            raise PlanError("Select Offline tones to generate test audio.")
        self.sync_notes()
        case = case_from(self.draft, original)
        provider = Fixture((self.draft["frequency_a"], self.draft["frequency_b"]))
        key = (self.draft["example"], case.text, case.bucket, provider.capabilities.provider)
        if key in self.histories:
            baseline = self.histories[key]["a"].get(1)
            case = case.model_copy(update={"id": baseline.take.metadata.case_id})
        if revise:
            if not self.tracks or key != self.active_key:
                raise PlanError("Generate the shared dialogue first.")
            other = "b" if revise == "A" else "a"
            if any(self.saved_draft[f"{k}_{other}"] != self.draft[f"{k}_{other}"]
                   for k in ("frequency", "emotion", "context")):
                raise PlanError("Keep the other take unchanged when revising.")
        prior = (retry, self.result.pair) if retry and self.result else None
        result = await generate(case, provider, Settings(), cache=self.cache, retry=prior,
                                revise=(revise, self.result.pair) if revise else None)
        self.hits += len(result.cache_hits)
        self.attempts += result.live_attempts
        for take in (result.pair.a, result.pair.b):
            m = take.metadata
            if m.take in result.cache_hits or ((retry or revise) and m.take != (retry or revise)):
                continue
            self.failures += int(m.status == "failed")
            if take.audio:
                self.latency.append(m.latency_ms)
                self.fixtures += int(m.source == "fixture")
        complete = result.pair.a.audio and result.pair.b.audio
        if not complete and key in self.histories:
            failed = next(t for t in (result.pair.a, result.pair.b) if not t.audio)
            raise PlanError(f"Take {failed.metadata.take}: {failed.metadata.error}. Previous pair preserved.")
        self.result, self.saved_draft = result, self.draft.copy()
        self.active_key = key
        if complete:
            tracks = self.histories.setdefault(key, {})
            for slot in "ab":
                if revise and revise.lower() != slot:
                    continue
                tracks[slot] = tracks.get(slot, RevisionHistory()).append(
                    getattr(result.pair, slot), *getattr(case, slot), provider.capabilities,
                    slot.upper() in result.cache_hits, self.accepted.get(slot))
            item = Stimulus(case, result.pair, provider.capabilities)
            self.frozen.setdefault(case.id if case.id != "CUSTOM" else item.revision, item)
            self.playlist.pop(item.revision, None)
            self.playlist[item.revision] = item
