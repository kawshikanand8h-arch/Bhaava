# Acoustic measurements · algorithm v1

The final dashboard also displays activity (the complement of the quiet fraction)
and level spread (P95 minus P10 of active block RMS in dB, requiring 30 active
blocks). These derive from the existing analysis v1 blocks and do not change the
legacy duration, RMS, pitch or silence measurements. Level spread is not a
measurement of hardware dynamic range.

These are descriptors, not emotion labels. The current studio measures
synthetic fixtures. No pitch, energy or spectral change establishes recognition.

## PCM and time

The waveform and analysis paths share PCM16 WAV decoding. Analysis accepts
8–48 kHz mono or stereo up to 60 seconds, averages channels and divides by
32768. Opposite-phase stereo can cancel. Digital silence is valid for DSP;
generation still rejects empty or entirely silent outputs. Duration = N / Fs
seconds. RMS = sqrt(sum(x²)/N) in full-scale units (FS). Compute both the
whole-clip value and non-overlapping block values, using the actual final
block length. Zero-crossing rate counts adjacent sign-bit changes divided
by N−1; zero is nonnegative and N=1 gives N/A.

Silence defaults to block RMS below 10^(−45/20) FS in 10 ms blocks. Sum
actual silent samples / Fs for seconds, and divide by total duration for the
fraction. Merge consecutive quiet blocks. Runs touching either boundary
count toward silence but not pauses. Internal runs of at least 150 ms are
pauses. Report count, arithmetic mean and longest duration; no pauses means
count zero and unavailable durations. `AnalysisConfig` controls threshold,
block length, minimum pause and pitch reliability.

## Spectrum and pitch

STFT: actual WAV sampling frequency, 40 ms symmetric Hann, 10 ms hop,
FFT length next power of two ≥ frame samples (1024 at 16 kHz), final frame
zero-padded. One-sided magnitudes divided by window sum, doubled except DC
and Nyquist. Bin frequency = k Fs / FFT length in Hz. Store
20 log10(max(magnitude, 10⁻⁶)) dBFS. The display pools frequency bands
and clips colors to −90…0 dBFS on common axes. Spectral centroid =
sum(frequency × magnitude) / sum(magnitude) across bins and frames before
log scaling. Zero spectral mass gives N/A.

F0 uses full 40 ms frames, 10 ms hop. Remove the mean, reject low AC RMS,
compute linear autocorrelation via zero-padded FFT and divide each lag by
the geometric mean of the two overlapping segment energies. Find local
maxima up to the 60 Hz period. Choose the earliest peak ≥0.75 and ≥97%
of the strongest peak, refine its lag with three-point parabolic interpolation
and retain only 60–950 Hz. A high upper bound covers the oscillator tests.
Report median, minimum, maximum and population standard deviation in Hz
over accepted frames, plus count and count/full frames. No valid pitches
means N/A statistics. No full frames means N/A ratio. Periodicity is a
voicing proxy; octave errors, noise and rapid pitch motion remain limitations.
Validation is synthetic, not a speech-corpus accuracy estimate.

Paired views show absolute values and second minus first. Missing operands
give N/A. Pitch gaps are not zero-filled. The session cache uses SHA-256 of
the WAV and the full algorithm configuration. It holds at most 24 entries
with a 64 MB spectrogram eviction threshold. Processing runs on demand.

Tests cover 16 kHz whole-period tones (RMS absolute tolerance 0.0001,
F0 within 1 Hz, pure-tone centroid within 3 Hz), a stronger second harmonic,
noise, short signals, silence, controlled gaps and invalid files.
