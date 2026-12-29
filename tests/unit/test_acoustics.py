from io import BytesIO
import wave

import numpy as np
import pytest

from bhaava.core.exceptions import InvalidAudio
from bhaava.services.acoustics import AcousticCache, AnalysisConfig, analyze, compare


def wav(x, rate=16000):
    out = BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(np.round(x*32767).astype("<i2").tobytes())
    return out.getvalue()


def sine(hz):
    return np.sin(np.arange(16000)*np.pi*hz/8000)


@pytest.mark.parametrize("hz,amp", [(220, 1), (440, .5), (550, .2), (880, .3)])
def test_known_signals(hz, amp):
    f = analyze(wav(amp*sine(hz)))
    assert f.duration == 1 and f.rms == pytest.approx(amp/np.sqrt(2), abs=.0001)
    assert f.pitch == pytest.approx(hz, abs=1) and f.centroid == pytest.approx(hz, abs=3)
    assert f.zcr == pytest.approx(2*hz/16000, abs=.0002)
    assert f.voiced_ratio == 1 and f.variability < 1
    assert f.spectrogram.shape == (97, 513) and len(f.energy) == 100


def test_harmonics_and_noise():
    f = analyze(wav(.25*sine(220)+.7*sine(440)))
    assert f.pitch == pytest.approx(220, abs=1)
    assert f.centroid == pytest.approx((220*.25+440*.7)/.95, abs=4)
    assert analyze(wav(np.random.default_rng(1).uniform(-.5, .5, 16000))).pitch is None


def test_silence_and_short_signal():
    f = analyze(wav(np.zeros(16000)))
    assert f.pitch is f.centroid is None and f.silence_ratio == 1
    assert f.voiced == f.rms == f.zcr == 0 and not f.pauses
    assert np.isfinite(f.spectrogram).all()
    short = analyze(wav(np.ones(1)))
    assert short.zcr is short.pitch is short.voiced_ratio is None
    assert all(v is None or np.isfinite(v) for _, *values in compare(f, short) for v in values)
    with pytest.raises(InvalidAudio):
        analyze(b"broken")


def test_pauses_and_cache():
    audio = wav(np.r_[np.zeros(1600), sine(220), np.zeros(4000), sine(440), np.zeros(3200)])
    cache = AcousticCache()
    f = cache.measure(audio)
    assert f.silence == pytest.approx(.55) and f.average_pause == f.longest_pause == .25
    assert f.pauses == ((1.1, 1.35),)
    assert cache.measure(audio) is f and cache.hits == 1
    assert not cache.measure(audio, AnalysisConfig(pause_ms=300)).pauses
    assert len(cache.entries) == 2
