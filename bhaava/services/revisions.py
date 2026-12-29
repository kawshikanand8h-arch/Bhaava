"""Immutable, append-only recording histories. Cursors are separate from audio."""
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioTake, ProviderCapabilities, Record, VoiceDirection
from bhaava.services.directions import CreativeDirection
from bhaava.utils.audio import validate_wav


class DirectionSnapshot(Record):
    intention: str
    scene: str
    setting: VoiceDirection
    advisory: CreativeDirection | None = None


class TakeRevision(Record):
    revision_id: UUID = Field(default_factory=uuid4)
    parent_id: UUID | None
    original_take_id: UUID
    number: int
    created: datetime = Field(default_factory=lambda: datetime.now(UTC))
    previous: DirectionSnapshot | None
    direction: DirectionSnapshot
    changed: tuple[str, ...]
    take: AudioTake
    permissions: ProviderCapabilities
    cache_hit: bool
    digest: str

    @property
    def label(self):
        return f"Take {self.take.metadata.take} · V{self.number}"


class RevisionHistory(Record):
    versions: tuple[TakeRevision, ...] = ()
    active: int = 0

    def get(self, number: int) -> TakeRevision:
        if not 1 <= number <= len(self.versions):
            raise PlanError("Unknown revision.")
        return self.versions[number - 1]

    @property
    def current(self):
        return self.get(self.active)

    def restore(self, number: int):
        if not self.get(number).permissions.allow_playback:
            raise PlanError("Playback not permitted.")
        return self.model_copy(update={"active": number})

    def append(self, take: AudioTake, intention: str, scene: str,
               caps: ProviderCapabilities, cached: bool, advisory: CreativeDirection | None = None):
        m = take.metadata
        if not take.audio or not caps.allow_playback or (m.provider, m.source) != (caps.provider, caps.source):
            raise PlanError("Only successful, permitted recordings can be versioned.")
        validate_wav(take.audio)
        parent = self.current if self.versions else None
        snapshot = DirectionSnapshot(intention=intention, scene=scene, setting=m.request.direction,
                                     advisory=advisory)
        if parent:
            old = parent.take.metadata
            if (old.request.dialogue != m.request.dialogue or old.request.voice != m.request.voice
                    or old.provider != m.provider or old.source != m.source or old.take != m.take):
                raise PlanError("This revision belongs to another performance.")
            if parent.take.metadata.take_id == m.take_id and snapshot == parent.direction:
                return self
        previous = parent.direction if parent else None
        changed = tuple(k for k in DirectionSnapshot.model_fields
                        if previous and getattr(previous, k) != getattr(snapshot, k))
        child = TakeRevision(
            parent_id=parent.revision_id if parent else None,
            original_take_id=parent.original_take_id if parent else m.take_id,
            number=len(self.versions) + 1, previous=previous, direction=snapshot,
            changed=changed, take=take, permissions=caps, cache_hit=cached,
            digest=sha256(take.audio).hexdigest(),
        )
        return RevisionHistory(versions=(*self.versions, child), active=child.number)


class SelectedTake(Record):
    slot: Literal["a", "b"]
    revision: TakeRevision


class RevisionComparison(Record):
    before: TakeRevision
    after: TakeRevision

    @classmethod
    def between(cls, history: RevisionHistory, left: int, right: int):
        if left == right:
            raise PlanError("Choose different versions.")
        return cls(before=history.get(left), after=history.get(right))
