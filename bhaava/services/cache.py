"""Session-local cache or private disk index over Phase 1 artifacts."""
import json
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from bhaava.core.exceptions import InvalidAudio
from bhaava.core.schemas import AudioTake, GenerationMetadata, GenerationRequest, ProviderCapabilities
from bhaava.services.audio_storage import private_dir, read_private, write_private
from bhaava.utils.audio import validate_wav


def cache_key(caps: ProviderCapabilities, request: GenerationRequest) -> str:
    fields = [caps.provider, caps.source, request.model_dump(mode="json")]
    return sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class AudioCache:
    def __init__(self, root: Path | None = None):
        self.root = root
        self.memory: dict[str, AudioTake] = {}

    def remember(self, caps: ProviderCapabilities, take: AudioTake) -> None:
        meta = take.metadata
        if not take.audio or not caps.allow_playback or meta.source != caps.source:
            return
        key = cache_key(caps, meta.request)
        if self.root is None or not caps.allow_storage:
            self.memory[key] = take
            return
        private_dir(self.root / "cache")
        entry = f"{meta.take_id} {sha256(take.audio).hexdigest()}"
        write_private(self.root / "cache" / key, entry.encode(), replace=True)

    def lookup(self, caps: ProviderCapabilities, request: GenerationRequest) -> AudioTake | None:
        if not caps.allow_playback or caps.unavailable_reason:
            return None
        key = cache_key(caps, request)
        try:
            if self.root is None or not caps.allow_storage:
                take = self.memory[key]
            else:
                root = self.root
                for directory in (root, root / "cache", root / "audio", root / "runs"):
                    if directory.is_symlink() or directory.stat().st_mode & 0o077:
                        return None
                index = root / "cache" / key
                uid, digest = read_private(index, 128).decode().split()
                record = root / "runs" / f"{UUID(uid)}.json"
                meta = GenerationMetadata.model_validate_json(read_private(record))
                if str(meta.take_id) != uid:
                    return None
                clip = root / "audio" / f"{meta.audio_ref}.wav"
                data = read_private(clip, 32 * 1024**2)
                if sha256(data).hexdigest() != digest:
                    return None
                take = AudioTake(metadata=meta, audio=data)
            m = take.metadata
            if (m.provider, m.source, m.request) != (caps.provider, caps.source, request):
                return None
            validate_wav(take.audio)
            return take
        except (OSError, KeyError, ValueError, InvalidAudio):
            return None
