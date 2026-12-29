"""Descriptive PCM features. No inference about listener perception."""
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal

import numpy as np
from pydantic import Field

from bhaava.core.exceptions import InvalidAudio
from bhaava.core.schemas import Record
from bhaava.utils.waveform import decode


class AnalysisConfig(Record):
    version: Literal[1] = 1
    silence_db: float = Field(default=-45, ge=-100, le=-5)
    block_ms: int = Field(default=10, ge=5, le=50)
    pause_ms: int = Field(default=150, ge=20, le=2000)
    periodicity: float = Field(default=.75, ge=.5, le=1)


@dataclass(frozen=True)
class Features:
    rate: int
    duration: float
    rms: float
    zcr: float | None
    centroid: float | None
    pitch: float | None
    minimum: float | None
    maximum: float | None
    variability: float | None
    voiced: int
    voiced_ratio: float | None
    silence: float
    silence_ratio: float
    pauses: tuple[tuple[float, float], ...]
    average_pause: float | None
    longest_pause: float | None
    waveform: np.ndarray
    energy: np.ndarray
    contour: tuple[float | None, ...]
    spectrogram: np.ndarray
    fft_size: int
    hop: int
    block: int
    silence_threshold: float

    @property
    def pause_count(self):
        return len(self.pauses)

    @property
    def activity(self):
        return 1 - self.silence_ratio

    @property
    def active_level_range(self):
        """P95−P10 in dB among active blocks, only with at least 30 eligible blocks."""
        active = self.energy[self.energy >= self.silence_threshold]
        if len(active) < 30:
            return None
        low, high = np.percentile(active, [10, 95])
        return float(20*np.log10(high/low))

MEASURES = {
    "duration": "Duration · s", "rms": "RMS · FS", "pitch": "Median F0 · Hz",
    "variability": "F0 SD · Hz", "silence_ratio": "Silence fraction", "centroid": "Centroid · Hz",
    "minimum": "Min F0 · Hz", "maximum": "Max F0 · Hz", "voiced": "Voiced frames",
    "voiced_ratio": "Voiced fraction", "zcr": "ZCR · per interval", "silence": "Silence · s",
    "pause_count": "Internal pauses", "average_pause": "Mean pause · s", "longest_pause": "Longest pause · s",
    "activity": "Active fraction", "active_level_range": "Active RMS spread · dB",
}


def compare(a, b):
    for field_name, label in MEASURES.items():
        x, y = getattr(a, field_name), getattr(b, field_name)
        yield label, x, y, None if x is None or y is None else y - x


def _pitch(frame, rate, threshold, periodicity):
    """Overlap-normalized autocorrelation via zero-padded FFT, gated on AC energy."""
    x = frame - frame.mean()
    if np.mean(x*x) < threshold**2:
        return None
    n = len(x)
    end = int(rate / 60) + 2
    size = 1 << (2*n-1).bit_length()
    ac = np.fft.irfft(abs(np.fft.rfft(x, size))**2, size)[:end]
    energy = np.r_[0., np.cumsum(x*x)]
    lag = np.arange(end)
    norm = np.sqrt(np.maximum(energy[n-lag] * (energy[n] - energy[lag]), 1e-24))
    r = ac / norm
    peaks = np.flatnonzero((r[1:-1] >= r[:-2]) & (r[1:-1] > r[2:])) + 1
    if not len(peaks) or r[peaks].max() < periodicity:
        return None
    # Earliest strong period avoids octave-down errors on repeated peaks.
    k = peaks[r[peaks] >= max(periodicity, .97*r[peaks].max())][0]
    left, mid, right = r[k-1:k+2]
    offset = .5 * (left-right) / (left-2*mid+right)
    hz = float(rate / (k+offset))
    return hz if 60 <= hz <= 950 else None


def analyze(data: bytes, config=AnalysisConfig()):
    rate, pcm = decode(data, allow_silence=True)
    n = len(pcm)
    if not 8000 <= rate <= 48000 or n > 60*rate:
        raise InvalidAudio
    x = pcm.mean(axis=1) / 32768
    block = round(rate*config.block_ms/1000)
    starts = np.arange(0, n, block)
    lengths = np.diff(np.r_[starts, n])
    energy = np.sqrt(np.add.reduceat(x*x, starts) / lengths)
    threshold = 10**(config.silence_db/20)
    quiet = energy < threshold
    silence = float(lengths[quiet].sum()/rate)
    bounds = np.flatnonzero(np.diff(np.r_[False, quiet, False])).reshape(-1, 2)
    pauses = tuple((float(i*block/rate), float(j*block/rate)) for i, j in bounds
                   if i and j < len(starts) and (j-i)*block*1000 >= rate*config.pause_ms)
    durations = [b-a for a, b in pauses]
    frame, hop = round(rate*.04), round(rate*.01)
    fft = 1 << (frame-1).bit_length()
    window = np.hanning(frame)
    count = max(1, 1 + int(np.ceil((n-frame)/hop)))
    padded = np.pad(x, (0, (count-1)*hop+frame-n))
    frames = np.lib.stride_tricks.sliding_window_view(padded, frame)[::hop]
    spec = np.empty((count, fft//2+1), dtype=np.float32)
    total = np.zeros(spec.shape[1])
    for i in range(0, count, 128):
        magnitude = abs(np.fft.rfft(frames[i:i+128]*window, fft)) / window.sum()
        magnitude[:, 1:-1] *= 2
        total += magnitude.sum(axis=0)
        spec[i:i+128] = 20*np.log10(np.maximum(magnitude, 1e-6))
    centroid = float(total @ np.fft.rfftfreq(fft, 1/rate) / total.sum()) if total.sum() > 0 else None
    contour = tuple(_pitch(x[i:i+frame], rate, threshold, config.periodicity)
                    for i in range(0, n-frame+1, hop))
    voiced = [p for p in contour if p is not None]
    stats = [float(fn(voiced)) if voiced else None for fn in (np.median, np.min, np.max, np.std)]
    starts = np.arange(min(n, 960))*n//min(n, 960)
    peaks = np.column_stack((np.minimum.reduceat(x, starts), np.maximum.reduceat(x, starts)))
    for array in (energy, peaks, spec):
        array.flags.writeable = False
    return Features(rate, n/rate, float(np.sqrt(np.mean(x*x))),
                    float(np.mean(np.diff(np.signbit(x)))) if n > 1 else None, centroid,
                    *stats, len(voiced), len(voiced)/len(contour) if contour else None,
                    silence, silence*rate/n, pauses, float(np.mean(durations)) if durations else None,
                    max(durations, default=None), peaks, energy, contour, spec, fft, hop, block, threshold)


@dataclass
class AcousticCache:
    entries: dict = field(default_factory=dict)
    hits: int = 0

    def measure(self, audio, config=AnalysisConfig()):
        key = sha256(audio).digest(), config
        if key in self.entries:
            self.hits += 1
            return self.entries[key]
        value = analyze(audio, config)
        while self.entries and (len(self.entries) >= 24 or
                sum(x.spectrogram.nbytes for x in self.entries.values()) + value.spectrogram.nbytes > 64_000_000):
            self.entries.pop(next(iter(self.entries)))
        self.entries[key] = value
        return value
