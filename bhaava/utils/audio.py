import math
import struct
import wave
from io import BytesIO

from bhaava.core.exceptions import InvalidAudio


def tone(hz: int) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", ""))
        samples = (int(4000 * math.sin(math.tau * hz * i / 16000)) for i in range(8000))
        output.writeframes(struct.pack("<8000h", *samples))
    return buffer.getvalue()


def validate_wav(data: bytes, *, allow_silence=False) -> None:
    """Phase 1 supports nonempty PCM16 WAV only."""
    if not isinstance(data, bytes) or len(data) < 44 or len(data) > 32 * 1024**2:
        raise InvalidAudio
    if int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise InvalidAudio
    try:
        with wave.open(BytesIO(data), "rb") as audio:
            if audio.getsampwidth() != 2 or audio.getnchannels() not in (1, 2):
                raise InvalidAudio
            n = audio.getnframes()
            frames = audio.readframes(n)
            if (not n or not audio.getframerate() or len(frames) != n * 2 * audio.getnchannels()
                    or (not allow_silence and not any(frames))):
                raise InvalidAudio
    except (wave.Error, EOFError, struct.error, ValueError, RuntimeError) as exc:
        raise InvalidAudio from exc
