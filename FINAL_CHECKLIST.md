# Bhaava final release checklist

## Local review

- [x] Backup baseline source and separately preserve the restricted spending ledger.
- [x] Recompute acoustic evidence from all four original WAVs and document the results.
- [x] Keep real evidence, synthetic rehearsal, developer impressions and independent judgments separate.
- [x] Make private import and playback independent of the network and provider credit.
- [x] Provide a separate consented participant workflow and aggregate scoring.
- [x] Document guarded 105B and Saaras validation.
- 105B live success is optional. Use manual direction in the release and describe the failed live checks accurately.
- [x] Check the clean candidate checksum, regression suite and dependency compatibility.
- [x] Inspect desktop/mobile browser views and the public-only screenshot.
- No paid validation, new recordings or community participation are needed for this release.
- [x] Recheck the [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq): midnight at the start of December 30 IST. Target 18:00 IST December 29.
- [ ] Confirm registration, Beta Testers email, pre-kickoff work eligibility and final form.
- [ ] Approve and publish the reviewed candidate and captioned demo; verify signed-out links.
- [ ] Submit through the official final form and retain its receipt.
- Independent listening is outside the current project scope.

**Suggested repository description:** Local voice direction and multilingual evaluation studio for comparing expressive speech takes.

**Suggested topics:** `speech-synthesis`, `audio-analysis`, `streamlit`, `malayalam`, `human-evaluation`, `creative-tools`, `sarvam-ai`.

**Suggested release commit:** `Prepare Bhaava for the Sarvam Year-End Hackathon`. Commit only the reviewed release directory with genuine author and date metadata.

Review only the allowlisted release copy. It contains top-level application entry points, requirements and sample settings, public case bank, `.streamlit/config.toml`, `bhaava/`, `tests/`, documentation and approved public-only screenshots. The release builder records the exact inventory.
