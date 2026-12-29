"""Offline archive for the four operator-supplied comparison recordings."""
import fcntl
import os
import wave
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Literal

from pydantic import Field

from bhaava.core.config import ROOT
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.core.schemas import Record
from bhaava.services.audio_storage import private_dir, read_private, write_private
from bhaava.utils.audio import validate_wav

# Order is part of the on-disk manifest and study protocol.
SLOTS = (("English", "happy"), ("English", "angry"), ("Malayalam", "happy"), ("Malayalam", "angry"))
LIMIT = 8_000_000


class Entry(Record):
    version: Literal[1] = 1
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    frames: int = Field(gt=0, le=22050*60)
    rate: Literal[22050] = 22050


@dataclass(frozen=True)
class Archived:
    language: str
    emotion: str
    entry: Entry
    audio: bytes

    @property
    def label(self):
        return f"{self.language} · {self.emotion.title()}"


def inspect(audio):
    validate_wav(audio)
    with wave.open(BytesIO(audio)) as wav:
        rate, frames = wav.getframerate(), wav.getnframes()
        if rate != 22050 or wav.getnchannels() != 1 or not rate//10 <= frames <= rate*60:
            raise InvalidAudio
    return Entry(digest=sha256(audio).hexdigest(), frames=frames)


class Archive:
    def __init__(self, root, source=None):
        self.root = Path(root)
        self.source = Path(source) if source else None
        if self.root.resolve().is_relative_to(ROOT.resolve()):
            raise PlanError("Put the recording archive outside the source directory.")

    @classmethod
    def configured(cls):
        if root := os.getenv("BHAAVA_ARCHIVE"):
            return cls(root, os.getenv("BHAAVA_RECORDING_SOURCE"))
        return None

    def _manifest(self, language, emotion):
        slot = SLOTS.index((language, emotion))
        return self.root / f"slot-{slot}.json"

    def _entry(self, language, emotion):
        return Entry.model_validate_json(read_private(self._manifest(language, emotion), 512))

    def _blob(self, entry):
        return self.root / f"{entry.digest}.wav"

    def _check_root(self):
        if self.root.is_symlink() or not self.root.is_dir() or self.root.stat().st_mode & 0o077:
            raise OSError("Archive requires an owner-only directory.")

    def get(self, language, emotion):
        self._check_root()
        entry = self._entry(language, emotion)
        audio = read_private(self._blob(entry), LIMIT)
        if inspect(audio) != entry:
            raise InvalidAudio
        return Archived(language, emotion, entry, audio)

    def available(self):
        clips = []
        for slot in SLOTS:
            try:
                clips.append(self.get(*slot))
            except (InvalidAudio, OSError, ValueError):
                continue
        return clips

    def import_slot(self, language, emotion):
        """Freeze the first attested bytes for each slot; recover only with an exact match."""
        manifest = self._manifest(language, emotion)
        private_dir(self.root)
        if self.source is None:
            raise PlanError("Configure the original recording directory.")
        original = self.source / f"{language.lower()}_{emotion}.wav"
        if original.is_symlink() or not original.is_file():
            raise OSError("Original unavailable.")
        with original.open("rb") as stream:
            audio = stream.read(LIMIT+1)
        if len(audio) > LIMIT:
            raise InvalidAudio
        entry = inspect(audio)
        # Serialize cross-slot duplicate checks and manifest publication.
        fd = os.open(self.root / ".import.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            existing = manifest.exists() or manifest.is_symlink()
            for slot in SLOTS:
                path = self._manifest(*slot)
                if not (path.exists() or path.is_symlink()):
                    continue
                saved = self._entry(*slot)
                if slot == (language, emotion) and saved != entry:
                    raise PlanError("Original differs from the frozen recording.")
                if slot != (language, emotion) and saved.digest == entry.digest:
                    raise PlanError("Duplicate recording belongs to another slot.")
            blob = self._blob(entry)
            try:
                intact = read_private(blob, LIMIT) == audio
            except OSError:
                intact = False
            if not intact:
                write_private(blob, audio, replace=True)
            if not existing:
                write_private(manifest, entry.model_dump_json().encode())
            self.get(language, emotion)
        return "Already verified" if existing and intact else "Recovered" if existing else "Imported"


def enabled(name):
    return os.getenv(f"BHAAVA_{name}") == "1"
