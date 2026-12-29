# Bhaava · final release · 28 December 2026

## Final verification

- **228 tests passed**, including all 224 preceding tests and four new checks for the private bind guard, private file reads and manual fallback when saved advice is invalid. The suite uses mocked Sarvam responses and blocks socket connections.
- Browser end-to-end checks cover the public demo audio, pilot reveal, provider switching, manual previews, pair creation, revision comparison and restoration. Checked 1920×1080, 1366×768 and 390×844 viewports. The genuine saved transcript review was reopened offline with its source data unchanged.
- Both Streamlit entry points check the bind address before exposing configured private paths or credentials. Private reads reject symlinks, special files, non-owner/non-private files and oversized content. Invalid saved 105B suggestions show a local warning and leave manual controls available.
- A clean Python 3.11 environment resolved 45 compatible packages, including Streamlit 1.69.0, Starlette 1.11.2 and Pillow 13.0.0. PyPI's advisory metadata flagged only Pillow's unpatched ImageMath issue; Bhaava does not use ImageMath or accept image uploads.
- All four original WAVs still match their archive copies. The ledger contains the same eight reservations. Genuine product evidence is the four comparison takes and one successful Saaras check; 105B remains optional. Independent listening is outside scope.
- The [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq) was rechecked December 28. The deadline is midnight IST between December 29 and 30. Aim for 18:00 IST December 29. The individual's Luma registration, emailed Beta Testers access, any prior-work restriction and the authenticated Discord final form remain entrant-side checks.

## December 26 · final release candidate

The second 105B attempt returned HTTP 400 in 875.84 ms. Its retained diagnostic has no parameter, provider code or raw body. The exact rejection reason is unknown. The ledger contains eight reservations: five successful TTS requests, one successful Saaras review and two failed 105B attempts.

The [v2 reference](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2) documents `sarvam-105b`, `reasoning_effort="low"`, and `json_object`. The former `json_schema` payload used `$defs`, `$ref`, nullable `anyOf` fields, numeric bounds and a regex. The docs do not establish which schema features this model accepts or whether any caused the 400. The app now requests `json_object`, gives the model the schema as prompt text, and applies strict Pydantic and distinct-emotion validation locally. It reports only allowlisted field names and provider error codes. The request cap, timeouts and budget are unchanged.

224 tests passed (216 retained, 8 added). The new allowlisted candidate is uncommitted and unpublished. Its manual direction workflow is ready for local review; live 105B success is unverified and does not gate submission.

## Earlier December 26 · first live integration follow-up

The ledger now contains seven reservations: five earlier successful TTS calls, one failed 105B attempt (789.92 ms), and one successful Saaras v4 review (1,366.30 ms). The two additional reservations were ₹1.3312 and ₹0.0245 respectively. Actual billed usage must be checked separately. The offline diagnosis made no provider calls.

The old 105B handler discarded the status and failure stage. No specific cause can be recovered. SDK 0.1.54a1 supports the configured v2 model and structured output. Mock requests verified the wire payload, 15-second timeouts, zero retries and the 2,048-token cap. Fixed an explanation constraint overwritten by a shared string pattern and added completion checks and sanitized diagnostics. Low reasoning effort now limits competition for the output budget. A successful live direction remains unverified.

One private Malayalam Happy review differs only by a terminal period. Raw WER 1/2 and CER 1/12; normalized WER 0/2 and CER 0/11. Human attribution remains pending. Independent listening is outside current scope. The dashboard displayed both texts and the original audio control with network access blocked and no change to the saved review or ledger.

216 tests passed (199 retained, 17 added); all 53 dependencies compatible. The previous release snapshot predates this follow-up.

## Earlier December 26 snapshot · before the two manual validations

The working suite now has 199 passing tests, up from 195. Added a public results reveal, offline review of saved 105B validation suggestions, selected-clip ASR cost previews and an isolated invitation-to-completion UI test. That test exposed stale rating fields at the final screen in Streamlit's test harness. The submission callback now commits the displayed step before drawing the next screen. Anonymous practice data remains separate.

Original audio was rechecked against all four archive copies. The full-precision recomputation reproduced the results. The five historical TTS reservations remain the only paid attempts. No live 105B or Saaras call and no new study data. A local public rehearsal uses the actual interface, two synthetic test tones and aggregate findings. Author narration, physical-device review, publication and the final entry are pending. The FAQ closes the event at 00:00 IST December 30; target 18:00 IST December 29.

## December 25 verification record

**Ready for local review, private rehearsal and permissioned study collection. Hold external submission until eligibility, media permissions and final links are confirmed.**

## Verified project state

- Baseline **180 passed** in both the working tree and an isolated extraction of the recovery archive. The archive contains 97 verified source files. Its checksum and installed package list are separate from an owner-only SQLite snapshot. The original experiment data and spending ledger were retained; all pre-existing reservation rows, limits, takes, keepers and votes match the snapshot.
- Four genuine English/Malayalam Happy/Angry WAVs imported byte-for-byte into a separate owner-only archive. The offline browser played original English clips to completion. The imported files were measured again and matched all previously reported values at three decimal places.
- Local ledger: one successful access probe and four successful controlled comparisons. None of the four logged warnings. No additional billable inference, automatic retry, publication, or contact with participants. The operator-reported balance was 1,100 credits; the separate 21-character probe's observed INR 0.02 is not an official tariff.
- Independent evaluation: awaiting participants. Developer comments are reported separately. Sarvam 105B and Saaras have contract tests and guarded live validation commands; live verification remains pending.

## Engineering verification

- **195 passed** in the regression suite on Python 3.11.16 after the feature changes, including from the clean public candidate, with test sockets blocked and provider transports mocked.
- Clean Python 3.11 environment installed all 53 packages from the local dependency cache; the dependency checker found no conflicts.
- Headless Firefox at **1920×1080, 1366×768 and 390×844**: public generation, revision creation and parent comparison, synthetic listening practice and demo; private demo and revelation, recording library, dashboard and no-response state; settings, Malayalam script preview and disabled live synthesis with no key. Checked the standalone participant invitation, consent and first judgment screen with isolated test fixtures. Checked screenshots for width and runtime exceptions. The candidate's test-tone pair and both genuine language pairs reached end-of-media. A headless viewport does not replace physical device or headphone testing.
- One clean candidate run reached loopback server health in **0.51 seconds**. Fixture waveform rendering is bounded and cached; archive comparisons render on demand. This is a local startup spot check, not a latency benchmark.
- The release allowlist contains 104 files plus the checksum manifest. Restricted configuration and media, participant files and raw ledgers are excluded. Audit covered source, tests, config, docs, dependencies, the public screenshot, PDF text and an OCR pass on 114 older and current local QA screenshots. No exact protected matches found in the inspected materials. No Git metadata or history was available in this workspace.

## Where to look

| Deliverable | Location |
|---|---|
| Installation, local launch and explicit live commands | [docs/INSTALLATION.md](docs/INSTALLATION.md) |
| Research, actual results, methodology and beta feedback | [docs/RESEARCH_REPORT.md](docs/RESEARCH_REPORT.md), [results](docs/EXPERIMENT_RESULTS.md), [methods](docs/EVALUATION_METHODS.md), [feedback](docs/BETA_FEEDBACK.md) |
| Architecture and privacy | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/PRIVACY.md](docs/PRIVACY.md) |
| Demo and submission | [DEMO.md](DEMO.md), [SUBMISSION.md](SUBMISSION.md), [FINAL_CHECKLIST.md](FINAL_CHECKLIST.md) |

The historical build log is preserved in the recovery archive. The fixed beta comparison remains exhausted. Use a freshly and separately authorized named experiment for any additional paid validation.

## Change inventory

- **Added application code and tests:** `listen.py`, `bhaava/validate_live.py`, `bhaava/services/recordings.py`, `bhaava/services/listener_study.py`, `bhaava/ui/archive.py`, `tests/integration/test_archive_study.py`.
- **Updated application code and tests:** `app.py`, `bhaava/services/{acoustics,directions,live,transcripts}.py`, `bhaava/ui/{beta_listening,live,studio,theme,verification}.py`, `tests/conftest.py`, `tests/integration/test_live.py`.
- **Added documentation:** `FINAL_CHECKLIST.md`, `docs/{ARCHITECTURE,EXPERIMENT_RESULTS,INSTALLATION,PRIVACY,RESEARCH_REPORT}.md`, `docs/ui-preview.png`.
- **Updated documentation and configuration:** `README.md`, `BUILD_STATUS.md`, `CHANGELOG.md`, `DEMO.md`, `SUBMISSION.md`, `docs/{ACOUSTIC_ANALYSIS,BETA_FEEDBACK,EVALUATION_METHODS}.md`, `.env.example`, `.gitignore`, `requirements.txt`.
- **Local artifacts:** Recovery archive and separately protected ledger snapshot, external archive and private launcher, browser evidence and research PDF, and a separate public release candidate with its file manifest.
