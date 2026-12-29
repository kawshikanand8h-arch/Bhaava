from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import ProviderCapabilities, VoiceDirection

UNAVAILABLE = "Speech unavailable in fixture commands. Use the guarded studio or one-request probe."


class DisabledSpeech:
    capabilities = ProviderCapabilities(
        provider="Sarvam's latest TTS model", source="live", unavailable_reason=UNAVAILABLE
    )

    def resolve(self, intention: str, slot: int) -> VoiceDirection:
        raise PlanError(UNAVAILABLE)

    async def synthesize(self, request, key) -> bytes:
        raise PlanError(UNAVAILABLE)
