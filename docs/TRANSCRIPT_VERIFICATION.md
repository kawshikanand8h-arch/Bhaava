# Dialogue fidelity and transcript discrepancy

## Saved private review

With private playback enabled, open **Research Dashboard → Transcript evaluation**.
The dashboard reads the review associated with the verified audio digest, checks
the language and recomputes the comparison locally. It never submits the clip.
Raw WER uses whitespace tokens with case and punctuation intact. Raw CER uses
all original Unicode code points, including whitespace. Normalized metrics
apply the rules below. Combining marks count as code points, not grapheme clusters.
The December 26 Malayalam Happy check is summarized in [results](EXPERIMENT_RESULTS.md).
Only a deliberate human save changes the review.

## What can be tested today

`Dialogue fidelity → Isolated text demonstration → Check Words` compares
two strings. It never reads or sends the oscillator recording. Try the preset
or edit the transcript for the current rendered script. Raw strings and
normalized token sequences are retained separately in the session. Each
distinct text pair has an independent practice review: Pending review,
Confirmed speech error, Acceptable variation, Transcription error or Uncertain.
Practice reviews cannot contribute to real speech results.

## Alignment

Normalize to Unicode NFC, optionally case-fold, split on whitespace and
remove a short list of boundary punctuation. Keep internal apostrophes,
decimal marks, digits, signs, Malayalam marks and script differences. Turn
case folding off for case-sensitive content. No transliteration or numerical
equivalence is assumed. Spaces do not necessarily delimit linguistic words
in Indian languages; suffixes, compounds, spelling choices and script
switching can change token counts without changing intended meaning.

For each reference/hypothesis prefix, take the minimum of a diagonal
match/substitution, deletion, or insertion. The base row and column count
edits from empty prefixes. Backtracking prefers diagonal, then deletion,
then insertion for deterministic ties. This is O(NM) time and space, bounded
to one million cells and 4,096 words per side. The UI escapes text before
marking removed and introduced words. Negation and digit warnings are
heuristics, not a semantic classifier.

`WER = (substitutions + deletions + insertions) / reference words`. It is
undefined for an empty reference and can exceed 100%. “I did not approve
the request.” versus “I did approve the request.” yields one deletion,
`not`, in six words: **16.67%**. This example is not a measurement of speech.
A real transcript discrepancy requires listening: ASR may be responsible.

## Saaras boundary

The [official Saaras guide](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras)
documents `speech_to_text.transcribe`, `saaras:v4`, `verbatim` and a 30-second
REST limit. Verbatim keeps fillers and can spell numbers as words. The
injected SDK interface checks origin, transfer permission, WAV and duration.
The speech workspace creates the SDK client after explicit approval. Local
tests use mock responses. No translation,
language inference from case IDs or automatic submission occurs. The
in-memory cache uses audio content digest and the full frozen model, mode
and language configuration. Hits reuse the raw transcript and realign it
against the requested script. Failures are not cached.

For saved English and Malayalam speech, the private review is attached to
the clip. CER uses code-point Levenshtein distance over the normalized words
joined by single spaces, divided by reference code points. Empty references
and comparisons above ten million cells return unavailable. Malayalam
combining marks count separately. WER and CER identify review candidates.

Before live use, verify transfer rights, consent, credentials, language
selection, SDK timeouts and billing controls. Bind reviews to actual recording
IDs and keep them separate from practice. Run `python -m pytest -q
tests/unit/test_transcripts.py tests/integration/test_studio.py` as one
command for multilingual, error-handling, privacy and UI checks.
