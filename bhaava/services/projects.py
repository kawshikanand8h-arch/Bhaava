"""Private project manifests reference only previously persisted, validated WAVs."""
import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.core.schemas import (AudioPair, AudioTake, Bucket, Case, CaseID, GenerationMetadata,
                                 GenerationResult, Record)
from bhaava.providers.fixture import Fixture
from bhaava.services.audio_storage import private_dir, read_private, write_private
from bhaava.services.cache import AudioCache
from bhaava.services.directions import CreativeDirection
from bhaava.services.listening import Stimulus
from bhaava.services.revisions import DirectionSnapshot, RevisionHistory, TakeRevision
from bhaava.utils.audio import validate_wav


class Draft(Record):
    example: CaseID
    language: Bucket
    dialogue: str
    emotion_a: str
    emotion_b: str
    context_a: str
    context_b: str
    frequency_a: str
    frequency_b: str


class SavedRevision(Record):
    revision_id: UUID
    parent_id: UUID | None
    original_take_id: UUID
    number: int
    created: datetime
    previous: DirectionSnapshot | None
    direction: DirectionSnapshot
    changed: tuple[str, ...]
    metadata: GenerationMetadata
    cache_hit: bool
    digest: str = Field(pattern="^[a-f0-9]{64}$")


class Scene(Record):
    example: CaseID
    versions: tuple[SavedRevision, ...]
    active: tuple[UUID, UUID]
    keeper: UUID | None


class Project(Record):
    schema_version: Literal[1]
    project_id: UUID
    name: str = Field(pattern=r"^[^/\\\x00-\x1f]{1,80}$")
    created: datetime
    modified: datetime
    draft: Draft
    rendered: Draft | None
    active_scene: int | None
    scenes: tuple[Scene, ...]
    experiments: tuple[UUID, ...]
    accepted: tuple[CreativeDirection | None, CreativeDirection | None] = (None, None)
    manual: tuple[str | None, str | None] = (None, None)


def check_content(project: Project):
    data = project.model_dump_json()
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if (not project.name.strip() or project.name in {".", ".."} or (key and key in data)
            or any(t in data.lower() for t in ("api-subscription-key", "sarvam_api_key=", "bearer "))):
        raise PlanError("Use a valid project name and remove any credentials.")
    allowed = {d.value for d in Fixture.capabilities.directions}
    for draft in (project.draft, project.rendered):
        if draft and not {draft.frequency_a, draft.frequency_b} <= allowed:
            raise PlanError("Unsupported saved frequency.")
    if project.active_scene is not None and not 0 <= project.active_scene < len(project.scenes):
        raise PlanError("Invalid active scene.")
    if (project.rendered is None) != (project.active_scene is None):
        raise PlanError("Inconsistent playback state.")
    for slot, note in zip("ab", project.accepted):
        if note:
            note.check_spans(project.draft.dialogue)
            if note.emotion != getattr(project.draft, f"emotion_{slot}"):
                raise PlanError("Direction does not match draft.")
    seen = set()
    for scene in project.scenes:
        if not scene.versions:
            raise PlanError("Empty scene.")
        for row in scene.versions:
            validate_metadata(row.metadata)
            if row.revision_id in seen:
                raise PlanError("Repeated version ID.")
            seen.add(row.revision_id)


def validate_metadata(meta):
    caps = Fixture.capabilities
    if (not caps.allow_storage or not caps.allow_playback or caps.unavailable_reason or meta.provider != caps.provider
            or meta.source != "fixture" or meta.request.voice not in caps.voices
            or meta.request.direction not in caps.directions or not meta.audio_ref
            or meta.status != "success" or meta.error):
        raise PlanError("Recording is not eligible for local storage.")


def recording(root: Path, meta: GenerationMetadata, digest: str) -> bytes:
    validate_metadata(meta)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise OSError("Unsafe audio root.")
    folder = root / "audio"
    if folder.is_symlink() or not folder.is_dir() or folder.stat().st_mode & 0o077:
        raise OSError("Missing or unsafe audio directory.")
    audio = read_private(folder / f"{meta.audio_ref}.wav", 32 * 1024**2)
    if sha256(audio).hexdigest() != digest:
        raise InvalidAudio
    validate_wav(audio)
    return audio


class Projects:
    def __init__(self, root: Path):
        self.root = root
        self.folder = root / "projects"

    def _prepare(self):
        if not Fixture.capabilities.allow_storage or Fixture.capabilities.unavailable_reason:
            raise PlanError("Local projects unavailable.")
        private_dir(self.root)
        private_dir(self.folder)

    def read(self, uid: UUID) -> Project:
        self._prepare()
        try:
            uid = UUID(str(uid))
            doc = Project.model_validate_json(read_private(self.folder / f"{uid}.json"), strict=True)
            check_content(doc)
            if uid != doc.project_id:
                raise ValueError
            return doc
        except (OSError, ValueError):
            raise PlanError("Invalid, missing or incompatible project manifest.") from None

    def catalog(self):
        if not self.folder.exists():
            return [], 0
        self._prepare()
        records, bad = [], 0
        for path in sorted(self.folder.glob("*.json")):
            try:
                records.append(self.read(UUID(path.stem)))
            except ValueError:
                bad += 1
        return records, bad

    def _publish(self, doc: Project, replace=False):
        self._prepare()
        check_content(doc)
        if any(p.name.casefold() == doc.name.casefold() and p.project_id != doc.project_id
               for p in self.catalog()[0]):
            raise PlanError("A project already uses that name.")
        path = self.folder / f"{doc.project_id}.json"
        payload = doc.model_dump_json(indent=2).encode()
        if len(payload) > 8_000_000 or path.is_symlink():
            raise PlanError("Project is too large or its path is unsafe.")
        write_private(path, payload, replace=replace)
        return doc

    def rename(self, uid, name, *, duplicate=False, expected=None):
        doc = self.read(uid)
        if expected and doc.modified.isoformat() != expected:
            raise PlanError("This project changed in another session. Reopen before renaming.")
        fields = dict(name=name.strip(), modified=datetime.now(UTC))
        if duplicate:
            fields.update(project_id=uuid4(), created=fields["modified"])
        return self._publish(Project(**{**doc.model_dump(), **fields}), replace=not duplicate)

    def save(self, state, name: str):
        if (state.cache.root != self.root or state.provider != "Offline tones"
                or not Fixture.capabilities.allow_storage or state.recovery_warning):
            raise PlanError("Use a permitted local project. Memory-only recordings cannot be saved.")
        existing = self.read(state.project_id) if state.project_id else None
        if existing and existing.modified.isoformat() != state.project_modified:
            raise PlanError("This project changed in another session. Reopen before saving.")
        if state.result and not state.tracks:
            raise PlanError("Finish or retry the incomplete pair before saving this project.")
        scenes, active = [], None
        for key, tracks in state.histories.items():
            if key == state.active_key:
                active = len(scenes)
            rows = []
            for slot in "ab":
                for v in tracks[slot].versions:
                    if (not v.permissions.allow_storage or not v.permissions.allow_playback
                            or v.permissions.provider != v.take.metadata.provider
                            or v.permissions.source != v.take.metadata.source):
                        raise PlanError("Recording storage was denied.")
                    try:
                        recording(self.root, v.take.metadata, v.digest)
                    except (InvalidAudio, OSError):
                        raise PlanError("Missing or memory-only recording. Start a new local project.") from None
                    rows.append(SavedRevision(**v.model_dump(exclude={"take", "permissions"}),
                                              metadata=v.take.metadata))
            keeper = state.keepers.get(key)
            scenes.append(Scene(example=key[0], versions=tuple(rows),
                                active=tuple(tracks[s].current.revision_id for s in "ab"),
                                keeper=keeper.revision.revision_id if keeper else None))
        now = datetime.now(UTC)
        doc = Project(schema_version=1, project_id=existing.project_id if existing else uuid4(),
                      name=name.strip(), created=existing.created if existing else now, modified=now,
                      draft=Draft(**state.draft), rendered=Draft(**state.saved_draft) if active is not None else None,
                      active_scene=active, scenes=tuple(scenes), experiments=state.experiment_ids,
                      accepted=tuple(state.accepted.get(s) for s in "ab"),
                      manual=tuple(state.manual.get(s) for s in "ab"))
        self._publish(doc, replace=existing is not None)
        state.project_id, state.project_name = doc.project_id, doc.name
        state.project_modified = doc.modified.isoformat()
        return doc

    def open(self, uid):
        from bhaava.ui.session_state import Studio

        doc = self.read(uid)
        state = Studio(doc.draft.model_dump(), root=self.root, cache=AudioCache(self.root),
                       project_modified=doc.modified.isoformat(),
                       project_id=doc.project_id, project_name=doc.name, experiment_ids=doc.experiments)
        active_key = None
        for index, scene in enumerate(doc.scenes):
            try:
                tracks = self._tracks(scene)
            except (InvalidAudio, OSError):
                state.recovery_warning = "Missing or damaged audio. Draft recovered; original manifest protected."
                continue
            first = tracks["a"].get(1).take.metadata
            script = first.request.dialogue
            key = (scene.example, script.text, script.language, first.provider)
            if key in state.histories:
                raise PlanError("Duplicate scene.")
            state.histories[key] = tracks
            if scene.keeper:
                state.active_key = key
                candidates = [(s, v.number) for s, h in tracks.items() for v in h.versions
                              if v.revision_id == scene.keeper]
                if len(candidates) != 1:
                    raise PlanError("Invalid keeper.")
                state.select(*candidates[0])
                state.active_key = None
            for baseline in (True, False):
                a, b = [tracks[s].get(1) if baseline else tracks[s].current for s in "ab"]
                pair = AudioPair(a=a.take, b=b.take)
                case = Case(id=first.case_id, bucket=script.language, text=script.text,
                            a=(a.direction.intention, a.direction.scene), b=(b.direction.intention, b.direction.scene))
                item = Stimulus(case, pair, Fixture.capabilities)
                if baseline:
                    state.frozen.setdefault(case.id if case.id != "CUSTOM" else item.revision, item)
                if a.direction.setting != b.direction.setting:
                    state.playlist[item.revision] = item
            if index == doc.active_scene:
                if not doc.rendered or doc.rendered.dialogue != script.text or doc.rendered.language != script.language:
                    raise PlanError("Invalid saved dialogue.")
                state.result = GenerationResult(pair=pair, live_attempts=0)
                state.saved_draft = doc.rendered.model_dump()
                active_key = key
        state.active_key = active_key
        state.sync_notes()
        state.accepted = {s: note for s, note in zip("ab", doc.accepted) if note}
        state.manual = {s: value for s, value in zip("ab", doc.manual) if value is not None}
        return state

    def _tracks(self, scene):
        tracks = {}
        for slot, cursor in zip("AB", scene.active):
            nodes = {}
            for saved in scene.versions:
                if saved.metadata.take != slot:
                    continue
                meta = saved.metadata
                parent = nodes.get(saved.parent_id)
                changes = tuple(k for k in DirectionSnapshot.model_fields
                                if parent and getattr(parent.direction, k) != getattr(saved.direction, k))
                if (saved.revision_id in nodes or saved.number != len(nodes)+1
                        or saved.changed != changes or meta.case_id != scene.versions[0].metadata.case_id
                        or (bool(nodes) != bool(parent)) or (not nodes and saved.parent_id)
                        or saved.previous != (parent.direction if parent else None)
                        or saved.direction.setting != meta.request.direction
                        or saved.original_take_id != (parent.original_take_id if parent else meta.take_id)
                        or (parent and (parent.take.metadata.request.dialogue != meta.request.dialogue
                                        or parent.take.metadata.request.voice != meta.request.voice))):
                    raise PlanError("Invalid revision ancestry.")
                audio = recording(self.root, meta, saved.digest)
                nodes[saved.revision_id] = TakeRevision(
                    **saved.model_dump(exclude={"metadata"}), take=AudioTake(metadata=meta, audio=audio),
                    permissions=Fixture.capabilities)
            if cursor not in nodes:
                raise PlanError("Unknown active revision.")
            tracks[slot.lower()] = RevisionHistory(versions=tuple(nodes.values()), active=nodes[cursor].number)
        return tracks
