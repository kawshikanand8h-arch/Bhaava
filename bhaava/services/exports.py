"""Exports contain only explicitly allowed fields, never internal records."""
from hashlib import sha256
from typing import get_args

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import ProviderCapabilities
from bhaava.services.directions import Emotion
from bhaava.services.revisions import TakeRevision
from bhaava.utils.audio import validate_wav


def permitted(v: TakeRevision, caps: ProviderCapabilities, *, audio: bool) -> bool:
    m = v.take.metadata
    for permission in (v.permissions, caps):
        if (permission.provider != m.provider or permission.source != m.source
                or permission.unavailable_reason):
            return False
        if audio and not (permission.allow_export and permission.allow_storage):
            return False
        if not audio and not permission.allow_sheet:
            return False
    return True


def export_audio(v: TakeRevision, caps: ProviderCapabilities) -> tuple[str, bytes]:
    if not permitted(v, caps, audio=True):
        raise PlanError("Audio export is not permitted.")
    data = v.take.audio
    if not data or sha256(data).hexdigest() != v.digest:
        raise PlanError("Recording does not match the revision.")
    validate_wav(data)
    prefix = "test-tone" if v.take.metadata.source == "fixture" else "take"
    return f"bhaava-{prefix}-{v.take.metadata.take}-v{v.number}.wav", data


def direction_sheet(v: TakeRevision, caps: ProviderCapabilities) -> str:
    if not permitted(v, caps, audio=False):
        raise PlanError("Direction export is not permitted.")
    brief = v.direction.advisory
    lines = ["Bhaava · Redacted direction sheet", v.label, "Creative notes only"]
    if brief:
        lines.extend([f"Emotion: {brief.emotion}", f"Secondary: {brief.secondary_emotion or 'none'}",
                      f"Delivery: {brief.delivery}", f"Pacing: {brief.pacing}",
                      f"Creative intensity: {brief.intensity:.2f}"])
    else:
        tone = v.direction.intention.casefold()
        lines.append("Manual intention: " + (tone if tone in get_args(Emotion) else "[redacted]"))
    if v.take.metadata.source == "fixture":
        lines.append("Offline test tone · No speech")
    return "\n".join(lines)


def session_summary(*, generated: int, revisions: int, hits: int, failures: int,
                    live: int, caps: ProviderCapabilities) -> str:
    if not caps.allow_sheet or caps.unavailable_reason:
        raise PlanError("Summary export is not permitted.")
    values = (generated, revisions, hits, failures, live)
    if any(type(v) is not int or v < 0 for v in values):
        raise PlanError("Invalid summary counts.")
    return (f"Bhaava · Local session\nFresh recordings: {generated}\n"
            f"Revisions: {revisions}\nCache hits: {hits}\nFailures: {failures}\n"
            f"Live requests: {live}\nNo listener or transcript findings included.")
