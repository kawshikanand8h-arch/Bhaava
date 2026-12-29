# Installation and operator runbook

Python 3.11 on Linux:

```sh
uv venv --python 3.11 .venv
. .venv/bin/activate
uv pip install -r requirements.txt -r requirements-sarvam.txt
uv pip check
python -m pytest -q
python -m streamlit run app.py --server.address 127.0.0.1
```

Use `requirements.txt` alone if only running the offline app. The full test suite needs the optional SDK. The `uv` cache can supply dependencies offline after initial download. `BHAAVA_OPEN_DEMO=1` opens the rehearsal directly. No application `.env` loader runs; export only the settings you need. Both browser apps require a loopback bind when a credential or private archive path is configured.

## Private demo and recovery

Set absolute paths to an eligible source directory and a distinct, owner-only archive directory outside the repository:

```sh
export BHAAVA_RECORDING_SOURCE="$HOME/Sarvam-private"
export BHAAVA_ARCHIVE="$BHAAVA_RECORDING_SOURCE/bhaava-archive"
BHAAVA_PRIVATE_PLAYBACK=1 BHAAVA_PRIVATE_DEMO=1 BHAAVA_OPEN_DEMO=1 \
  python -m streamlit run app.py
```

Start with no key for an offline demonstration. In **Settings**, attest the originals and retention permission and choose **Import / verify / recover**. There are four fixed English/Malayalam Happy/Angry slots. After import, the source directory may be disconnected; preserve the archive. If a copy fails validation, reconnect the originals and re-run recovery. Missing or mismatched originals do not get replaced by a new API call. Configure a separate protected preservation process for archive data if needed.

## Independent listening

Outside the current hackathon scope. Retained here for future permissioned use.

Confirm permitted listener playback. Start the operator studio with `BHAAVA_PRIVATE_PLAYBACK=1 BHAAVA_PRIVATE_LISTENING=1`. Issue one code per participant under **Blind Listening**. Run a second process using only the eligible archive:

```sh
env -i HOME="$HOME" PATH=/usr/bin LANG=C.UTF-8 BHAAVA_ARCHIVE="$BHAAVA_ARCHIVE" \
  BHAAVA_PRIVATE_LISTENING=1 .venv/bin/python -m streamlit run listen.py --server.port 8502 --server.address 127.0.0.1
```

Hand over `http://127.0.0.1:8502` and the code in person. Stop the operator instance if participants are alone at this workstation. Follow [evaluation methods](EVALUATION_METHODS.md) and report aggregate results only. If a participant requests withdrawal, use their code to identify the matching SHA-256 token in the private `listening.sqlite3`; remove that token's `judgments` rows and its `invites` row in a transaction after verifying the match. Never edit the request ledger to remove study data.

## Manual live validation

The following are free local previews:

```sh
python -m bhaava.probe
python -m bhaava.validate_live 105b
BHAAVA_PRIVATE_PLAYBACK=1 python -m bhaava.validate_live saaras --language Malayalam
```

The Malayalam Happy check is already saved. Use **Research Dashboard → Transcript evaluation** with private playback enabled. Do not resend it. Two 105B attempts failed; the second returned HTTP 400 with no retained parameter. Live validation is optional for submission. Only after reconciling both attempts, reviewing pricing and separately authorizing a fresh request, set the API key privately and run the following once from the current project checkout. Limits are in paise; automatic retries are disabled.

```sh
.venv/bin/python -m bhaava.validate_live 105b --language English \
  --experiment direction-check-03 --execute --authorize --ceiling-paise 140
```

The request sends “You came back.” and the scene “Show a joyful reunion versus an angry confrontation.” to `POST https://api.sarvam.ai/v2/chat/completions` with `model="sarvam-105b"`, `reasoning_effort="low"`, `max_tokens=2048` and `response_format={"type":"json_object"}`. No audio is sent. If it fails, retain the reservation, use the sanitized diagnostic and continue with manual directions.

On December 26 the [official pay-as-you-go rates](https://docs.sarvam.ai/api/getting-started/pricing) exclude GST. 105B: ₹10 per million uncached input tokens, ₹0.25 cached and ₹25 per million output tokens including applicable reasoning. A conservative 128,000 input and 2,048 output reservation is ₹1.3312 against ₹1.40. Saaras: ₹0.49/minute, billed per second. Malayalam Happy is 2.160 seconds; reserve 3 seconds (₹0.0245 against ₹0.03). These are local reservation limits, not guarantees of the final invoice. Without a configured archive the ASR dry run reports the 30-second REST maximum.

After a successful 105B validation, reopen the English example in Director Studio and choose **Review saved 105B directions · offline**. The CLI retains the validated suggestions privately so edits, acceptance and rejection need no further inference. Verify each attempt against the ledger and dashboard. Stop for any uncertainty. Review the first transcript together before considering other clips. A pending or failed reservation is not automatically freed. TTS uses separately verified pricing; see [Sarvam validation](SARVAM_VALIDATION.md). The fixed beta experiment remains exhausted.
