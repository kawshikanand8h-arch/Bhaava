from io import BytesIO
import wave

import numpy as np
import pytest

from bhaava.core.exceptions import InvalidAudio
from bhaava.utils.audio import tone
from bhaava.utils.waveform import envelope


def test_tone_envelope():
    duration, peaks = envelope(tone(440), 40)
    assert duration == 0.5 and peaks.shape == (40, 2)
    np.testing.assert_allclose(peaks[:, 1], 4000 / 32768, atol=0.0001)
    np.testing.assert_allclose(peaks[:, 0], -4000 / 32768, atol=0.0001)


def test_stereo_no_cancellation():
    buf = BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((2, 2, 8000, 0, "NONE", ""))
        wav.writeframes(np.array([[32767, -32768], [0, 1], [-9, 8]], dtype="<i2").tobytes())
    seconds, peaks = envelope(buf.getvalue(), 2)
    assert seconds == 3 / 8000
    np.testing.assert_array_equal(peaks * 32768, [[-32768, 32767], [-9, 8]])


@pytest.mark.parametrize("bad", [b"", tone(440)[:80], None])
def test_invalid_wav(bad):
    with pytest.raises(InvalidAudio):
        envelope(bad)
