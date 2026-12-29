# Beta feedback · English and Malayalam expressive direction

**Product:** Sarvam's latest TTS model · **Status:** Ready to copy into the feedback form if approved.

December 26 evidence check: 4/4 successful comparison requests, 0/4 reporting warnings. Independent listening is outside the current scope. Relative median F0 changes were +29.9% and +4.4% for the English and Malayalam pairs respectively, computed before rounding.

## Reproducible case

Compare Happy and Angry tags on “You came back.” in English and “നീ വന്നല്ലോ.” in Malayalam with the same requested speaker and settings: pace 1.0, pitch 0, loudness 1.0, 22,050 Hz WAV, no sound tags. Authorized operators can inspect the exact applied controls in the private demo. The four original recordings replay without generation. All four requests returned valid audio without provider warnings; local measured request time was approximately 1.52–2.26 seconds. No follow-up synthesis was requested for this report.

## What worked

- The developer heard distinguishable Happy and Angry deliveries and described Malayalam as natural and native-sounding.
- Angry had higher pitch and RMS in both language pairs. English F0 moved 173.578→225.491 Hz; Malayalam 247.337→258.170 Hz. RMS moved 0.132→0.161 and 0.170→0.212 respectively. Silence duration moved 0.582→0.672 s and 0.723→0.694 s respectively.
- The same controls produced valid WAVs in both languages with no reported warnings. The different pitch and timing changes warrant replication; they do not establish weaker Malayalam emotion control.

## Actionable requests

1. Document a small, reproducible cross-language direction matrix with speaker, language and emotion support and examples. Include how to interpret support versus performance on a specific take.
2. Provide machine-readable effective controls and structured warning codes where available. This would let developers separate accepted tags from effective behavior without treating acoustics as proof.
3. Clarify billing for tagged characters, credits versus displayed currency and which pricing information is authoritative. One prior 21-character probe showed INR 0.02; the comparison charge and official beta tariff are unverified.
4. Test the case above over several lines and listeners who speak both languages. Collect pronunciation and speaker consistency separately from emotional recognition.

## Separate integration observations

One live Saaras v4 check on Malayalam Happy differed only by a terminal period. Raw WER was 50% and CER 8.33%; both normalized rates were zero. Show punctuation separately from lexical changes when reviewing very short lines. This single comparison cannot establish a speech or transcription defect.

Two 105B direction requests failed. The second returned HTTP 400 without a retained rejected field. We are testing JSON object mode offline; the evidence does not establish a provider defect or direction quality.
