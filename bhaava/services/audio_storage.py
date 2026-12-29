import os
from pathlib import Path
from stat import S_ISREG
from tempfile import NamedTemporaryFile

from bhaava.core.schemas import AudioTake, ProviderCapabilities


def private_dir(folder: Path) -> None:
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_mode & 0o077:
        raise PermissionError("Storage requires private directories.")


def write_private(path: Path, payload: bytes, *, replace: bool = False) -> None:
    """Publish complete files; replace only indices or versioned manifests."""
    output = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        if replace:
            os.replace(output.name, path)
        else:
            os.link(output.name, path)
    finally:
        Path(output.name).unlink(missing_ok=True)


def read_private(path: Path, limit: int = 8_000_000) -> bytes:
    """Callers supply a verified parent and a fixed or UUID-derived filename."""
    # Validate the opened file rather than checking a path and reopening it.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        status = os.fstat(stream.fileno())
        if not S_ISREG(status.st_mode) or status.st_uid != os.geteuid() or status.st_mode & 0o077:
            raise OSError("Missing or unsafe private file.")
        if status.st_size > limit:
            raise OSError("Oversized private file.")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise OSError("Oversized private file.")
        return data


def save(take: AudioTake, caps: ProviderCapabilities, root: Path) -> None:
    meta = take.metadata
    if not caps.allow_storage or meta.provider != caps.provider or meta.source != caps.source:
        raise PermissionError("Storage not permitted.")
    for folder in (root, root / "audio", root / "runs"):
        private_dir(folder)
    audio_path = root / "audio" / f"{meta.audio_ref}.wav"
    if take.audio:
        write_private(audio_path, take.audio)
    try:
        write_private(root / "runs" / f"{meta.take_id}.json", meta.model_dump_json(indent=2).encode())
    except OSError:
        if take.audio:
            audio_path.unlink(missing_ok=True)
        raise
