# Private projects · manifest v1

**Projects → New project** creates a named local workspace. **Save project**
captures the current draft and all rendered histories, including active
cursors, preferred revision per script, accepted notes, manual fallback,
scene text and linked experiment UUIDs. **Open project** replaces the working
session. For multiple scripts use **Load rendered dialogue** to revisit the
stored pair without synthesis. Save unsaved edits first. **Rename project**
and **Duplicate project** operate on the selected saved manifest using the
name field. Duplication copies the saved state under a new ID; the immutable
audio files are shared. Names must be unique ignoring case.

`data/projects/<UUID>.json` is a strict Pydantic document with schema version,
ID, UTC timestamps, draft and last rendered settings, scene arrays, references
and revision snapshots. A revision includes its parent, original identity,
change set, generation metadata and SHA-256. Audio is read from
`data/audio/<audio_ref>.wav`, never from a path provided in JSON. The loader
checks IDs, supported fixture settings, matching scripts and voices, ordered
ancestry, active cursors, keeper membership, WAV integrity and private modes.
Version mismatches and malformed manifests are rejected, not migrated.

Only permitted local fixtures can be persisted. Switch on local storage
**before** generating. Changing the toggle does not convert a memory-only
history. No WAV payloads, SDK settings, credentials, responses, practice
reviews or DSP arrays belong in project JSON. Keep secrets out of creative
text. The configured API key and common credential markers are rejected.
Private files are local plaintext: protect the owner account and backups.

The storage root and subdirectories must be owner-only; symlinks at managed
paths are refused. A same-directory temporary file is flushed and fsynced,
then linked exclusively for new IDs or atomically replaced for updates.
Interrupted temporary files are ignored by the JSON catalog. A missing or
damaged recording skips its affected scene and protects the saved manifest.
Restore the original WAV from a private backup and reopen. Back up the full
private data directory together, not JSON alone. Use one local writer at a
time; concurrent editing and power-loss recovery across files are not guaranteed.
