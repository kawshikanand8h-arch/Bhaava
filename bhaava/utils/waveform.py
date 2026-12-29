"""PCM16 overview; min/max per pixel retains transients and opposing channels."""
import wave
from io import BytesIO

import numpy as np

from bhaava.utils.audio import validate_wav


def decode(data: bytes, *, allow_silence=False):
    validate_wav(data, allow_silence=allow_silence)
    with wave.open(BytesIO(data), "rb") as wav:
        count = wav.getnframes()
        samples = np.frombuffer(wav.readframes(count), dtype="<i2").reshape(count, wav.getnchannels())
        return wav.getframerate(), samples


def envelope(data: bytes, width: int = 520) -> tuple[float, np.ndarray]:
    rate, samples = decode(data)
    if width < 1:
        raise ValueError("Width must be positive")
    count = len(samples)
    starts = np.arange(min(count, width)) * count // min(count, width)
    low = np.minimum.reduceat(samples.min(axis=1), starts)
    high = np.maximum.reduceat(samples.max(axis=1), starts)
    return count / rate, np.column_stack((low, high)) / 32768.0
