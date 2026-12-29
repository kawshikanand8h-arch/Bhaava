"""Explicit Flash-only EN01 SDK boundary. No credential loading, fallback or client factory."""
import asyncio
import base64
from io import BytesIO
import wave

from bhaava.core.exceptions import InvalidAudio, PlanError, safe_failure
from bhaava.core.schemas import ProviderCapabilities, Voice, VoiceDirection
from bhaava.services.credits import FLASH, CreditBudget, ReservationDenied
from bhaava.utils.audio import validate_wav


class BulbulFlash:
    capabilities = ProviderCapabilities(
        provider="Sarvam Bulbul v4 Flash", source="live",
        voices=(Voice(model_version=FLASH, speaker="simran_en_customer",
                      language="Indian English", audio_format="wav"),),
        directions=tuple(VoiceDirection(control="pace", value=p) for p in ("1.0", "1.15")),
    )

    def __init__(self, async_client, budget: CreditBudget, *, allow_playback=False):
        if not isinstance(budget, CreditBudget):
            raise ReservationDenied("A shared Flash budget is required.")
        self.client = async_client
        self.budget = budget
        self.capabilities = self.capabilities.model_copy(update={"allow_playback": allow_playback is True})

    def resolve(self, intention, slot):
        # Fixed pace experiment, independent of creative emotion labels.
        return self.capabilities.directions[slot]

    @classmethod
    def payload(cls, request):
        if (request.voice not in cls.capabilities.voices or request.direction not in cls.capabilities.directions
                or request.dialogue.text != "You made it." or request.dialogue.language != "Indian English"):
            raise ReservationDenied("Flash validation is limited to the approved English test line.")
        return dict(model=FLASH, text=request.dialogue.text, language_code="en-IN",
                    speaker=request.voice.speaker, pace=float(request.direction.value),
                    speech_sample_rate=16000, output_audio_codec="wav")

    async def synthesize(self, request, key):
        if not self.capabilities.allow_playback or not key or not key.get_secret_value().strip():
            raise ReservationDenied("Flash playback permission and credentials are required.")
        if self.client is None:
            raise ReservationDenied("The preflight has no transport.")
        payload = self.payload(request)
        self.budget.reserve(FLASH, len(payload["text"]))
        try:
            reply = await self.client.text_to_speech.convert(
                **payload, request_options={"max_retries": 0, "timeout_in_seconds": 15})
            if len(reply.audios) != 1 or len(reply.audios[0]) > 8_000_000:
                raise InvalidAudio
            data = base64.b64decode(reply.audios[0], validate=True)
            validate_wav(data)
            with wave.open(BytesIO(data)) as wav:
                if wav.getframerate() != 16000:
                    raise InvalidAudio
            return data
        except (asyncio.CancelledError, InvalidAudio, TimeoutError):
            self.budget.stop()
            raise
        except Exception as exc:
            self.budget.stop()
            # SDK exceptions can include response headers and bodies.
            error = RuntimeError(safe_failure(exc))
            error.status_code = getattr(exc, "status_code", None)
            raise error from None
