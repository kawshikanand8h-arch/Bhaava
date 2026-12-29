# Reproducible fixture experiments

`python -m bhaava.evaluate --dry-run` checks the frozen primary plan, provider
readiness, fresh budgets and the private simulation cache without creating a
run, synthesizing or making network requests. No live executor is enabled.

```sh
python -m bhaava.evaluate --simulate --seed 42 --reports
python -m bhaava.evaluate --simulate --resume UUID
python -m bhaava.evaluate --simulate --resume UUID --retry-failures
python -m bhaava.evaluate --simulate --resume UUID --investigate MX01 A 550 --reports
python -m bhaava.evaluate --dry-run --extended --budget 24
```

Replace `UUID` with the printed ID. Baseline order is EN01, EN02, ML01, ML02,
MX01, MX02. `--extended` appends EN03/04, ML03/04 and MX03/04. The text
categories are Indian English, Malayalam and Malayalam-English code-switching.
They are not provider language codes. `--budget` defaults to 12 fresh fixture
calls (0–24); `--investigation-budget` defaults to 4 (0–4). Cache hits cost
no fresh calls. Additional cases on an empty cache require additional budget.
The CLI prints baseline and investigation summaries separately.

`ExperimentConfiguration` records version, seed, case scope and budgets.
`ExperimentRun` freezes exact case data, requests, seeded proposed clip order
and target in `ExperimentCase` objects. The seed determines assignments, not
runtime, timestamps or unique IDs. `ExperimentManifest` validates against
the current bank and resolver on resume and refuses drift. `ExperimentResult`
contains immutable `ExperimentAttempt` records, with revision/parent UUID,
timestamp, digest, cache flag, provider, model version, speaker, language,
dialogue, actual direction, recording ID, status, latency and sanitized failures.
The generation service renders one planned slot at a time. Its unused pair
placeholder is not an attempt. Metadata on hits retains the original latency.

Each checkpoint writes `data/simulations/<UUID>.json` atomically. Use a single
writer. The first success per case/slot/setting is locked; completed attempts
must be a prefix of any update. Resume fills untouched slots. Review failures
before opting into retry; failures use budget and remain in the denominator.
An investigation links to the first baseline and changes only frequency.
Missing files do not authorize replacing a valid result. Restore the private
recordings from backup. An interruption between WAV storage and checkpoint
can leave a reusable cached file; this is a local fixture runner, not a billing ledger.

`ExperimentSummary` counts fresh successes / fresh attempts, cached slots,
unfilled slots and median latency of successful fresh requests. Unfilled
includes unattempted slots and failed slots without a valid retry. Each run
uses the isolated `data/simulations/{cache,runs,audio}` namespace, never
creator examples. `--reports` regenerates `EXPERIMENT_PROTOCOL.md`,
`EVALUATION_REPORT.md` and `BETA_FEEDBACK.md` under the run ID with storage,
playback and sheet grants. The report reads digest-checked WAVs, marks missing
ones unavailable and lists individual recording IDs. Only the provided case
bank supplies script text. No submissions, participant IDs or provider secrets.
