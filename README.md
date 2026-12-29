# Bhaava

**Same words. Same voice. Can you hear the difference?**

Bhaava is a local expressive speech direction and evaluation workstation for creators and researchers. It keeps dialogue fixed while you direct, compare and revise takes, then separates what the signal measures from what a listener actually hears.

[Watch the narrated 90-second demo (MP4)](docs/Bhava-90s_Demo.mp4). It shows the local workflow with synthetic narration, labeled test tones and published pilot measurements.

## Community Cloud

Deploy the `community-cloud` branch with entry point `streamlit_app.py`, Python 3.11 and an empty Secrets field. This public entry point shows the offline rehearsal, manual direction and take revision with synthetic tones, and published pilot measurements. It never contacts Sarvam or loads private archives. Visitor edits and generated tones are session-only. The complete local workstation remains on `main`.

## What you can do

- **Direct:** Preview validated emotion and sound controls, choose a language and speaker, and set pace, pitch and loudness. Keep a single variable fixed for controlled work or use independent creative settings.
- **Compare and restore:** Generate, regenerate one take, branch from an earlier revision, and keep a preferred recording. Reopen saved local projects and play restored audio without a new request.
- **Study:** Replay the original English and Malayalam recordings from an eligible private archive. Compare waveforms, spectrograms, pitch and energy. Collect consented blind judgments through a separate participant app.
- **Review wording:** Compare normalized dialogue and transcripts, inspect word differences and record a human decision. A transcript discrepancy may be an ASR error.

| Sarvam product | Role | Evidence |
|---|---|---|
| Sarvam's latest TTS model | Expressive speech from validated scripts | Four genuine comparison recordings, plus a separate historical access probe |
| Sarvam 105B | Two editable performance directions with explanations | Two live attempts failed; JSON mode tested with mocks. Manual direction remains available |
| Saaras v4 | Verbatim transcription for wording review | One successful Malayalam Happy check; private offline review available |

## Start locally

Python 3.11 and `uv`, from the repository root:

```sh
uv venv --python 3.11 .venv
. .venv/bin/activate
uv pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Open **http://127.0.0.1:8501**. No credential or restricted asset is required.

- **Director Studio → Generate Pair** uses clearly labeled synthetic test tones by default. Change one frequency and revise; use **Revision Comparison** to compare and restore.
- **Demo → Reveal the speech experiment** shows both original lines and the published pilot measurements. The two audible examples are synthetic pitch references. The public package contains no speech recordings.
- **Research Dashboard** describes the genuine pilot results and enables detailed plots when an eligible private archive is configured.
- **Blind Listening** inside the operator app is practice by default. The independent study uses `listen.py` on a separate local port.

[Installation, private demo and guarded live validation](docs/INSTALLATION.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Privacy](docs/PRIVACY.md) · [Demonstration script](DEMO.md)

To run the full test suite, install `requirements-sarvam.txt` in the same environment and run `python -m pytest -q`. Tests block socket connections and exercise Sarvam adapters with mocked responses. Bhaava is a local-first workstation, not an authenticated multi-user service.

![Director Studio showing the original dialogue and two labeled synthetic-test players](docs/ui-preview.png)

## Architecture

```mermaid
flowchart LR
  UI[Streamlit operator studio] --> Plan[Typed dialogue and script validator]
  Plan --> Test[Local PCM test tones]
  Plan --> Gate[Persistent SQLite spending gate]
  Gate --> TTS["Sarvam's latest TTS model"]
  Gate --> Chat[Sarvam 105B direction]
  Gate --> ASR[Saaras wording review]
  TTS --> Takes[Private versioned takes]
  Original[Operator-supplied WAVs] --> Archive[Private digest-verified archive]
  Archive --> DSP[NumPy signal analysis]
  Archive --> Listen[Separate participant app]
  Listen --> Votes[Private judgments]
  DSP --> UI
  Votes --> UI
```

Streamlit · NumPy · pandas · Pydantic · SQLite · HTTPX · optional Sarvam SDK.

## What the pilot found

Each language used the same line and requested speaker for both takes. Median F0 rose from **173.578 to 225.491 Hz** in English and **247.337 to 258.170 Hz** in Malayalam. RMS also increased in both pairs; silence fraction moved in opposite directions across languages. The developer heard the intended contrast and described Malayalam as natural and native-sounding. That observation is not an independent rating.

Four recordings cannot establish general emotion recognition, consistent speaker identity or language-wide outcomes. Independent listening is outside the current project scope. One saved wording check differed only in final punctuation. See [experiment results](docs/EXPERIMENT_RESULTS.md) for raw and normalized measurements.

[Research report](docs/RESEARCH_REPORT.md) · [Exact results](docs/EXPERIMENT_RESULTS.md) ·
[Evaluation methods](docs/EVALUATION_METHODS.md) · [Beta feedback](docs/BETA_FEEDBACK.md)

**Kawshik Anand VS** · B.Tech CSE-AI · Amrita School of Computing, Amritapuri

Solo project · Sarvam Year-End Hackathon · intended Beta Testers track
