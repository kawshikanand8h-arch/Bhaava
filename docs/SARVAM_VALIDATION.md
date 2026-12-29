# Sarvam validation · 25 December 2026

The first authorized beta TTS probe verified entitlement and genuine speech
generation (see [build status](../BUILD_STATUS.md)). Billing and playback
rights still need confirmation. The default studio uses synthetic tones.

## Local setup

From the project root:

```sh
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-sarvam.txt
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest -q
.venv/bin/python -m bhaava.probe
```

The last command is a dry run. Keep `SARVAM_API_KEY` in the environment.
Never use it as a command argument. The authorized operator supplies the exact
identifier for **Sarvam's latest TTS model** in `private/tts-model`, mode
0600, inside a 0700 `private/` directory. This workspace is configured.
Do not copy that file, private materials, recordings, participant records,
logs, cached dependencies or the local environment into release artifacts.

## Price gate

The supplied reference gives no price. The [public price table](https://docs.sarvam.ai/api/getting-started/pricing)
checked 25 December lists other TTS products. Their prices do not establish
this rate. No hackathon credit conversion is assumed. Confirm account terms,
taxes, rounding, minimum and whether tags are billed. If organizers cannot
verify a conservative INR bound, the custom speech studio and priced probe
remain blocked. The fixed controlled beta experiment has its own observed-cost
option described below.

Only after confirmation create `private/pricing.json` (0600). JSON fields:

| Field | Operator-supplied value |
|---|---|
| `verified_through` | ISO date through which the verified rate applies |
| `micro_inr_per_character` | Positive integer upper bound in millionths of INR per character, including any applicable overhead |
| `minimum_micro_inr` | Nonnegative integer per-request minimum in the same units |
| `probe_ceiling_micro_inr` | Explicit positive first-request ceiling in those units |

This is a local operator attestation. Software cannot independently confirm
an account contract. The reservation is `max(minimum, 21 × unit rate)` for
the probe. A different billing basis
requires a verified upper bound before use. No price file ships with the project.

## Manual access check

**Unknown cost, CLI only:** the following command authorizes a potentially
billable request. A one-request limit cannot guarantee a monetary spending
ceiling. Available account credits do not establish a price or currency
conversion. Run only if you accept that risk.

```sh
.venv/bin/python -m bhaava.probe --authorize-one --acknowledge-unknown-cost
```

Both flags are required when pricing is unavailable. Unknown cost is recorded
as null. This option is rejected if a verified tariff is configured.
For a separately approved check with verified pricing and a monetary ceiling:

```sh
.venv/bin/python -m bhaava.probe --authorize-one
```

Both modes share one reservation in `private/live.sqlite3`. A pending, failed
or successful attempt blocks both modes, including concurrent launches using
that ledger. This protection is local; avoid running from separate copies.
One English REST request, `aparna_en_companion`, `<happy>You came back!`,
21 Unicode code points including the tag, 22,050 Hz WAV, 90-second HTTP
timeouts, no redirects, retries, chat, ASR or other model calls. WAV bytes
are validated and discarded. The private ledger records the attempt and
sanitized outcome. A second invocation cannot spend again against that
ledger. Do not delete or reset it. Inspect the dashboard after every attempt.
This authorization does not enable experiments or authorize media use.

400: check settings; 401/403: check authentication; 402: quota; 422: confirm
entitlement; 429: rate limit; 503/504: temporary failure. Reconcile timeouts,
failures and pending attempts before considering any separately authorized run.

## Studio

Use `.venv/bin/python -m streamlit run app.py` on loopback. Select the
speech provider. Open **Experiment settings · request budget & authorization**
below the two previews. Verify transfer, recording, retention and playback permissions
before authorizing a named experiment. Authorization, maximum requests and
paise ceiling default to off/zero. The first reservation fixes maximum limits
for that experiment; lowering the UI allowance restricts the current session.
SQLite transactions reserve before dispatch across local processes. Failed
attempts stay charged against the limit and lock the run. No automatic retry.
Use **Emergency stop** or `touch private/STOP` to block future dispatches,
including the second take. An in-flight request may complete. Clear the file
manually only after reconciliation. Limits are per experiment, not account-wide.
The private database is local and unencrypted. Use a trusted single operator.

105B sends scene and dialogue only on request. **Accept A/B** copies allowed
controls into editable fields. Check both previews and explicitly accept the
scripts before synthesis. **Check Words** requires separate transfer consent
and sends one eligible live recording. Published PAYG estimates before GST:
105B ₹10/M input and ₹25/M output, reserve ₹1.3312 for 128k input plus
2,048 output; Saaras ₹0.49/minute, reserve up to ₹0.245 for 30 seconds.
These rates are gated through 31 December 2026. SDK calls disable retries
and redirects and use 15-second timeouts. Verify actual plan and taxes first.
See [chat](https://docs.sarvam.ai/api/token-factory/chat-completions) and
[transcription](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe).

## Controlled plan

In Director Studio, select the beta speech provider, then **Controlled beta
listening**. Preview the fixed Happy/Angry scripts for “You came back.” and
“നീ വന്നല്ലോ.”. Both use `aparna_en_companion`, 22,050 Hz WAV, pace 1.0,
pitch 0.0, loudness 1.0 and no sound effects.

Under **Pricing mode**, keep **Verified pricing** and set the experiment
spending ceiling if a verified tariff is configured. Otherwise, select
**Observed cost**. The estimate uses the Sarvam dashboard's INR 0.02 charge
for the 21-character probe, scaled by the lengths of the two tagged scripts.
Actual costs can vary and observed-cost mode has no monetary ceiling. The
first reservation fixes the pricing mode for the experiment.

For each language separately, check **Confirm private playback permission for
…**. In observed-cost mode, review the pair estimate and check **I accept that
the actual cost for … may vary**. Then check **Authorize the two … TTS
requests** and click **Generate … pair**. The workflow allows up to four TTS
attempts in the shared local ledger. A pending, failed or interrupted pair
requires usage review; no automatic retries, 105B calls or Saaras calls run.
The access probe has its own single-use reservation.

Listen with the two players and compare the common-scale waveforms, duration,
estimated median pitch, RMS and silence. Inspect the provider warnings. Review
word fidelity, speaker consistency and whether the intended contrast is audible.
These acoustic measurements do not establish emotion recognition.
Audio stays in session memory; **Discard session audio** removes the session's
copy without restoring the request allowance. Keep the studio on a trusted
local session for approved private listening.
