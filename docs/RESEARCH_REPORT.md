# Bhaava · Directing the same words across languages

**Kawshik Anand VS** · B.Tech CSE-AI · Amrita School of Computing, Amritapuri

Sarvam Year-End Hackathon · pilot December 25 · integration review December 26, 2026

## Research question

Can identical dialogue delivered by the same synthetic speaker communicate distinguishable emotions across different languages?

Changing dialogue to make a performance feel different complicates editing and conceals the effect of delivery. Bhaava holds the script constant within a language, makes direction explicit, and records evidence at three levels: requested intent, measured signal and what a listener reports.

## Design and controls

Sarvam's latest TTS model generated a Happy and an Angry take of “You came back.” in English and “നീ വന്നല്ലോ.” in Malayalam. The selected speaker configuration, pace 1.0, pitch 0, loudness 1.0, PCM WAV output at 22,050 Hz, and absence of sound effects were held fixed. There was one successful attempt per condition (4/4). The originals remain privately stored. The fixed speaker setting does not establish perceived identity.

## Observations

| Recording | Duration | RMS (FS) | Median F0 | Silence fraction |
|---|---:|---:|---:|---:|
| English Happy | 1.680 s | 0.132 | 173.578 Hz | 34.7% |
| English Angry | 1.680 s | 0.161 | 225.491 Hz | 40.0% |
| Malayalam Happy | 2.160 s | 0.170 | 247.337 Hz | 33.5% |
| Malayalam Angry | 2.320 s | 0.212 | 258.170 Hz | 29.9% |

Rechecked December 26 from original samples. Relative to Happy, Angry had higher median F0 in English (+51.914 Hz, +29.9%) and Malayalam (+10.833 Hz, +4.4%). RMS rose 21.7% and 25.1%, respectively. Silence moved in opposite directions. No warnings were reported (0/4).

The developer heard a contrast and described Malayalam as natural and native-sounding. This was unblinded. Independent listening is outside the current project scope.

## Wording and direction checks

Saaras v4 returned a transcript for Malayalam Happy. Only the final full stop differed. Raw word and character error rates were 1/2 (50%) and 1/12 (8.33%); normalized rates were 0/2 and 0/11. Attribution remains open. Two 105B attempts failed without usable directions. The second returned HTTP 400, but its diagnostic did not identify a cause.

## Methods and limitations

Analysis decodes PCM16 to full-scale units. It reports the median of accepted periodic frames rather than assigning pitch to silence or unvoiced sounds. RMS represents signal strength, not perceived loudness. Silence is operationally defined at −45 dBFS over approximately 10 ms blocks. See [algorithm details](ACOUSTIC_ANALYSIS.md) and [full measurements](EXPERIMENT_RESULTS.md). No acoustic measurement alone establishes perceived emotional correctness.

A single line per language and one take per condition prevent separation of language, phonetics, recording realization and intended emotion. A single wording check cannot establish pronunciation quality or recognition accuracy.

## Reproduction and next evidence

Use the private offline configuration in [Installation](INSTALLATION.md). Import the original archive once from **Settings**, then open **Research Dashboard → Acoustic comparison**. Select each language pair and examine its relative differences. Reproduction of the measurements needs no provider request. Generated speech should only be regenerated in a separately authorized experiment.

Open **Transcript evaluation** for the saved local review. Future research could vary lines and speakers.
