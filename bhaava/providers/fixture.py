from bhaava.core.schemas import GenerationRequest, ProviderCapabilities, Voice, VoiceDirection
from bhaava.utils.audio import tone


class Fixture:
    """Slot-indexed test sounds. No linguistic or emotional interpretation."""

    capabilities = ProviderCapabilities(
        provider="local test tones (not speech)",
        source="fixture",
        voices=tuple(
            Voice(model_version="sine-v1", speaker="oscillator", audio_format="wav", language=b)
            for b in ("Indian English", "Malayalam", "Malayalam-English")
        ),
        directions=tuple(VoiceDirection(control="frequency_hz", value=v)
                         for v in ("440", "660", "330", "550", "880")),
        allow_storage=True,
        allow_playback=True,
        allow_listeners=True,
        allow_export=True,
        allow_sheet=True,
    )

    frequencies = ("440", "660")

    def __init__(self, frequencies: tuple[str, str] = frequencies):
        self.frequencies = frequencies

    def resolve(self, intention: str, slot: int) -> VoiceDirection:
        return VoiceDirection(control="frequency_hz", value=self.frequencies[slot])

    async def synthesize(self, request: GenerationRequest, key) -> bytes:
        return tone(int(request.direction.value))
