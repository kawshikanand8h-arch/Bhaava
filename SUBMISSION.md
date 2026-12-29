# Bhaava · submission draft

- **Title:** Bhaava — Same words. Same voice.
- **One line:** A local speech direction and research studio for comparing how the same line sounds under different emotional instructions.
- **Entrant:** Kawshik Anand VS · B.Tech CSE-AI · Amrita School of Computing, Amritapuri · solo.
- **Intended track:** Beta Testers.
- **Repository:** Paste the signed-out URL of the approved GitHub repository after publication.
- **Demo:** Paste the signed-out URL of the approved captioned 90-second cut after upload.
- **Live deployment:** None; Bhaava runs locally without credentials in the public rehearsal.

## 50 words

Bhaava is an expressive speech workstation that lets directors compare two performances of one line. It preserves original recordings and tracks revisions, then measures changes in pitch, energy, timing, and silence. A private listening workflow separates what the model was asked to express from what independent listeners actually hear themselves.

## 150 words

The same dialogue can convey celebration or frustration, but a creator needs a way to compare takes without changing the script. Bhaava is a local workstation for expressive speech direction and multilingual evaluation. It keeps dialogue fixed, validates controls, and preserves recordings and revisions for offline playback. In a small four-recording pilot with Sarvam's latest TTS model, I generated Happy and Angry takes in English and Malayalam using the same requested speaker. The Angry takes had higher median pitch and RMS in both pairs, but the size of the differences varied. I heard the contrast and found the Malayalam natural. Independent listening is outside the current scope. A live Saaras check on the Malayalam Happy recording matched both words after punctuation normalization. Both 105B direction attempts failed. The studio retains manual controls, a private archive and guarded request budgets. Future work could repeat the experiment across additional speakers and texts.

## Project and differentiation

- **Problem:** Creative intent is subjective, and rewriting a line obscures whether delivery made the difference. Retesting also costs credits if the recording is lost.
- **Solution:** A two-take studio with typed direction controls, immutable revision records, offline archive recovery and a separate private listening app. The research dashboard compares same-line conditions and exposes acoustic metrics without equating them to recognition.
- **Architecture:** Streamlit, Pydantic script validation, a persistent SQLite reservation gate, Sarvam adapters, digest-verified PCM and NumPy signal analysis. Consented participant judgments are stored separately from scripts, audio and ledger data.
- **Product use:** Genuine expressive TTS in English and Malayalam. One live Saaras v4 wording check succeeded. Two 105B attempts failed and yielded no usable directions. The submission does not depend on 105B.
- **Challenge:** Keeping shared dialogue and controls fixed while allowing revision; preserving private evidence and unknown-cost history; separating transcription suggestions from synthesis errors; showing meaningful results before any independent listening.
- **Findings:** Median F0 increased +51.914 Hz in English and +10.833 Hz in Malayalam for Angry versus Happy. RMS rose in both pairs. All four succeeded without reported warnings. Developer observations are unblinded.
- **Limits and future work:** Four clips, two lines, one requested speaker. Independent listening is outside scope. Repeat across lines and speakers.

## Verified organizer information

Rechecked December 28, 2026: [event](https://www.sarvam.ai/year-end-hackathon) and [FAQ](https://www.sarvam.ai/year-end-hackathon/faq). The sprint runs from 00:00 IST December 25 until **00:00 IST December 30**. Aim for **18:00 IST December 29**. Solo work is allowed. Registration is closed. Select one track; Beta Testers access is emailed. Genuine TTS and Saaras usage satisfy the public requirement to use at least one Sarvam product. Leaderboard points contribute 10%, judges 90%. The final form and any additional rules are announced on [Discord](https://discord.com/invite/5rAsykttcs); the progress form is separate. Individual registration, track access and any prior-work restriction require the organizer's records.

**Disclosure:** The offline studio, tests, projects and revision workflow began before kickoff, December 22–24. On December 25 the project added genuine English and Malayalam evidence, private archive and study tooling. December 26 work included a public results view, live validation and demo production. December 28 work finalized local safety checks, verification and release packaging. Share only the captioned test-tone video and the reviewed source package.

## Build-in-public drafts

**1 — Workflow.** I added an offline reveal to Bhaava. Try two labeled test tones, then see what changed in four real English and Malayalam speech takes. The original speech stays private. @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

**2 — Findings.** Same words, different direction. In Bhaava’s four-clip pilot, Angry had higher median pitch than Happy: +29.9% in English and +4.4% in Malayalam. Two lines can’t establish a language effect. @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

**Final showcase.** Bhaava lets me direct the same line twice, compare pitch and timing, and preserve each revision. My solo pilot used Sarvam's latest TTS model. I checked one Malayalam take with Saaras. [approved demo URL] @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

## Final submission checklist

- [ ] Confirm Luma registration, Beta Testers email and prior-work rules using your organizer access. Open the final form from Discord.
- [ ] Approve and publish the reviewed source and captioned video to the chosen accounts. Verify both URLs signed out.
- [ ] Paste those URLs and the answers above into the official final form, include the prior-work disclosure, and retain its confirmation.

Recruitment, community posts, leaderboard updates and separate feedback submission are outside this finalization pass. The [TTS feedback](docs/BETA_FEEDBACK.md) is ready if the final form asks for it.
