from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(pattern=r"\S")]
Bucket = Literal["Indian English", "Malayalam", "Malayalam-English"]
CaseID = Annotated[str, StringConstraints(pattern=r"^((EN|ML|MX)0[1-4]|CUSTOM)$")]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class Dialogue(Record):
    text: Text
    language: Bucket


class SceneContext(Record):
    intention: Text
    description: Text


class Case(Record):
    id: CaseID
    bucket: Bucket
    text: Text
    a: tuple[Text, Text]
    b: tuple[Text, Text]

    @property
    def scenes(self) -> tuple[SceneContext, ...]:
        return tuple(SceneContext(intention=i, description=d) for i, d in (self.a, self.b))


class VoiceDirection(Record):
    """A resolved provider control, never a scene description."""
    control: Text
    value: Text


class Voice(Record):
    model_version: Text
    speaker: Text
    audio_format: Literal["wav"]
    language: Bucket


class ProviderCapabilities(Record):
    provider: Text
    source: Literal["live", "fixture"]
    unavailable_reason: Text | None = None
    voices: tuple[Voice, ...] = ()
    directions: tuple[VoiceDirection, ...] = ()
    allow_storage: bool = False
    allow_playback: bool = False
    allow_listeners: bool = False
    allow_export: bool = False
    allow_sheet: bool = False
    allow_transcription: bool = False


class GenerationRequest(Record):
    dialogue: Dialogue
    voice: Voice
    direction: VoiceDirection

    @model_validator(mode="after")
    def language_matches(self):
        if self.dialogue.language != self.voice.language:
            raise ValueError("Dialogue and voice language differ")
        return self


class GenerationMetadata(Record):
    take_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    case_id: CaseID
    take: Literal["A", "B"]
    provider: Text
    source: Literal["live", "cached", "fixture"]
    request: GenerationRequest
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    status: Literal["success", "failed", "skipped"]
    error: Text | None = None
    audio_ref: UUID | None = None


class AudioTake(Record):
    metadata: GenerationMetadata
    audio: bytes | None = Field(default=None, exclude=True, repr=False)

    @model_validator(mode="after")
    def consistent_result(self):
        ok = self.metadata.status == "success"
        if ok != bool(self.audio) or ok != bool(self.metadata.audio_ref):
            raise ValueError("Audio and reference required only for successful takes")
        return self


class AudioPair(Record):
    a: AudioTake
    b: AudioTake

    @model_validator(mode="after")
    def matched(self):
        a, b = self.a.metadata, self.b.metadata
        if (a.take, b.take) != ("A", "B") or a.case_id != b.case_id or a.provider != b.provider:
            raise ValueError("Mismatched take identities")
        if a.request.voice != b.request.voice or a.request.dialogue != b.request.dialogue:
            raise ValueError("Mismatched dialogue or voice")
        return self


class GenerationResult(Record):
    pair: AudioPair
    live_attempts: int = Field(ge=0, le=2)
    storage_errors: tuple[str, ...] = ()
    cache_hits: tuple[Literal["A", "B"], ...] = ()
