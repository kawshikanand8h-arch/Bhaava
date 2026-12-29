# Independent listening · methods and operator protocol

**Outside the current project scope.** This protocol is retained for potential future work. No independent results are claimed.

**Question:** Do listeners recognize the intended Happy/Angry contrast in these four fixed clips? The program reports recognition of the supplied stimuli; it cannot measure general emotion recognition.

## Collection

1. Obtain explicit permission for private playback to independent participants. Keep the operator private demo and the participant experience separate. Do not allow participants to rehearse on these four clips.
2. Recruit 10–15 independent volunteers who can understand the English and Malayalam stimuli. Explain what is collected and the right to stop; offer headphones and a quiet environment. Exclude the creator and anyone already exposed to the answer key or stimuli. Do not collect names in Bhaava.
3. Start the operator and participant processes as in [Installation](INSTALLATION.md). Issue one random code per consenting person under **Blind Listening → Independent study**. Reuse the same code after an interruption. Once the codes have been delivered in person, close the operator tab before the participant uses the machine. The participant app has no creator navigation, review data or answer reveal.
4. The participant accepts consent, hears four clips in random order, answers Happy, Angry or Unsure, and rates confidence, naturalness and pronunciation from 1 to 5. After four responses the participant rates speaker consistency across all four clips and may leave non-identifying feedback. Participants never see source filenames or requested delivery settings.
5. One code permits one judgment per clip. A completed code cannot vote again. SQLite stores the randomized order, consent text, frozen recording digests, ratings and completion state. A closed browser can resume an incomplete round. A code is not a verified identity; prevent issuing multiple codes to the same person operationally.

## Scoring

- Count completed participants and consented incomplete sessions separately. Incomplete sessions contribute no eligible judgments. An unused invitation is not a participant.
- Count every judgment from a completed eligible session. Unsure remains in the denominator and never counts as correct. Show correct/eligible overall and per language, target-by-response confusion matrices, and medians and sample counts for confidence, naturalness, pronunciation and speaker consistency.
- From at least 10 completed people with variation between participants, display exploratory 95% percentile bootstrap intervals (5,000 resamples, fixed seed, resample participants and keep their judgments together). Intervals are conditional on the clips and the recruited sample. No clip-level binomial interval is reported.
- Keep personal developer observations, rehearsal guesses, fixture data, revision preferences and ASR discrepancies outside this analysis. No independent participants have been evaluated as of this report.

## Analysis and limitations

Controlled factors and exact acoustic measurements are in [Experiment results](EXPERIMENT_RESULTS.md). View paired plots on common time and amplitude scales. Activity is the complement of the −45 dBFS quiet fraction, not a voice activity model. Active RMS spread is the 95th minus 10th percentile of nonquiet block RMS in dB, withheld below 30 active blocks. The dashboard treats expected emotion, measured cues, participant choices and model notes as separate fields.

Language familiarity, headphones, order effects, changing phonetic material across languages, one speaker configuration and one clip per condition all limit interpretation. Report nonresponse and inclusion criteria. Do not draw a population-level conclusion from a convenience sample.
