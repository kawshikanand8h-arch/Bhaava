# Revision engine

`Director Studio → Studio.render_pair → services.generation.generate → validated
requests → per-take cache / fixture → RevisionHistory.append`

## Identity and rendering

The working history key is example, exact text, language and provider. Each
side has its own tuple of frozen Pydantic `TakeRevision` objects. V1 is the
baseline. Each child has a new UUID, parent UUID, ordinal, UTC timestamp,
original take ID, previous and current snapshots, changed fields, capability
snapshot, audio digest and cache-hit flag. `take.metadata` holds the case ID,
actual provider, origin, audio reference and generation latency. Its immutable
request contains the exact script, voice, model version, language, format
and resolved control. A cache hit retains the original latency; it contributes
no fresh latency sample. A note-only change may reuse exactly the same recording.

The existing pair planner checks both directions before synthesis. A revision
pins the opposite `AudioTake` even when the audio cache is empty. Script or
voice changes require a new pair. Unchanged synthesis settings cannot be
re-rendered via Revise. A failed revision updates failure accounting without
replacing the successful pair, history or selection. The draft remains editable.

## Branches and playback

Restore moves an active cursor and repopulates the editor from the snapshot.
It performs no synthesis or cache lookup. The next child branches from that
cursor; sequence numbers never rewind. Select pins a specific revision
independently of the cursor. Compare reads two versions of the same track,
defaulting to the chosen version's parent. Both use the same PCM preview.

The first complete pair per case is retained separately from subsequent
versions. Listening sessions already in progress hold their original frozen
stimuli. A test-tone baseline is never an eligible speech baseline. No actual
six-case speech study was frozen. Phase 4 adds explicit [project save and
reload](PROJECT_PERSISTENCE.md) for versions backed by permitted private WAVs.
Other trees remain session-only.

## Export and tests

Audio downloads check both capture-time and current permissions, origin,
provider, digest and WAV structure. No unknown grant enables export. Fixture
WAV filenames explicitly say `test-tone`. A separate sheet permission
allows only controlled vocabulary and numeric creative values; no scene,
dialogue, free-text rationale, participant records, paths or provider details.
The session summary accepts only nonnegative integer counters.

Run `python -m pytest -q tests/unit/test_revisions.py tests/unit/test_exports.py
tests/integration/test_studio.py` (as one command). Coverage includes
branching, cache reuse, failures, selection after navigation, changed bytes,
storage denial and redaction. Before connecting a speech provider, verify
its control mapping, playback, retention and redistribution grants separately.
