# Experiment results · four genuine comparison recordings

## Recomputed from the original PCM16 WAVs

All four WAVs are mono, 22,050 Hz. All five recomputed measurements match the independently supplied prior values when rounded to the reported three decimals. Duration comes from the WAV frame count. The other measurements use analysis v1.

| Language | Intention | Duration (s) | RMS (FS) | Median F0 (Hz) | Silence fraction | Silence (s) | Voiced frames | Request latency (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| English | Happy | 1.680 | 0.132 | 173.578 | 0.347 | 0.582 | 51 | 1,769.07 |
| English | Angry | 1.680 | 0.161 | 225.491 | 0.400 | 0.672 | 60 | 1,522.28 |
| Malayalam | Happy | 2.160 | 0.170 | 247.337 | 0.335 | 0.723 | 109 | 2,260.86 |
| Malayalam | Angry | 2.320 | 0.212 | 258.170 | 0.299 | 0.694 | 159 | 1,819.85 |

All four comparisons were matched to successful ledger entries by the fixed compiled script. None had provider warnings. Local archive digests verify the copied bytes against the supplied originals; the ledger does not contain a provider audio digest. Latency includes the provider round trip and local decoding, not just model compute. Actual charges on these four attempts are unknown locally. The earlier **INR 0.02 for 21 characters** was an observed dashboard row for the separate probe, not a tariff or credit conversion.

## Angry minus Happy

Rechecked December 26 from the originals against the archived copies. Relative change is 100 × (Angry − Happy) / Happy, calculated from full precision when the denominator is nonzero. The silence fraction difference is also shown in percentage points (pp).

| Measure | English Δ | English relative Δ | Malayalam Δ | Malayalam relative Δ |
|---|---:|---:|---:|---:|
| Duration | 0.000 s | 0.0% | +0.160 s | +7.4% |
| RMS | +0.029 FS | +21.7% | +0.043 FS | +25.1% |
| Median F0 | +51.914 Hz | +29.9% | +10.833 Hz | +4.4% |
| Silence fraction | +5.345 pp | +15.4% | −3.584 pp | −10.7% |
| Silence duration | +0.090 s | +15.4% | −0.030 s | −4.1% |

Malayalam had higher measured F0 and RMS for both corresponding takes, but the words, phonetics, timing and voiced-frame counts differ. These contrasts cannot isolate a language effect.

## Perception and fidelity

- **Developer observation:** The two intentions sounded distinguishable; Malayalam sounded natural and native to the developer. No numeric rating was assigned.
- **Independent listening:** Outside the current project scope. No judgments or recognition scores are reported.

## December 26 · separate live checks

- **105B:** Two failed attempts; no validated direction pair. The first diagnostic was generic (789.92 ms). The second recorded HTTP 400 (875.84 ms) without a rejected field. The switch to JSON object mode is verified with mocks only. Manual directions remain available.
- **Saaras v4:** One successful verbatim request, Malayalam Happy, 2.160 s. Recomputed from the saved private result: both texts already NFC. Raw whitespace tokenization gives one substitution of two reference tokens because the final period is attached to the second word. Raw CER is one deletion in 12 Unicode code points including the space (8.33%). With edge punctuation removed, both words match: zero substitutions, insertions or deletions, WER 0/2 and CER 0/11. No word is missing. No human classification recorded.
