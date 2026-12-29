import asyncio
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError, safe_failure
from bhaava.core.schemas import (
    AudioPair, AudioTake, Case, GenerationMetadata, GenerationResult, Voice,
)
from bhaava.providers.base import Provider
from bhaava.services.audio_storage import save
from bhaava.services.cache import AudioCache
from bhaava.services.credits import ReservationDenied
from bhaava.services.validation import plan
from bhaava.utils.audio import validate_wav


async def generate(
    case: Case, provider: Provider, settings: Settings, *,
    live: bool = False, storage: Path | None = None, voice: Voice | None = None,
    cache: AudioCache | None = None,
    retry: tuple[str, AudioPair] | None = None,
    revise: tuple[str, AudioPair] | None = None,
    only: str | None = None,
) -> GenerationResult:
    caps = provider.capabilities
    if only is not None and (only not in ("A", "B") or live or retry or revise):
        raise PlanError("Single-slot planning is for offline experiments only.")
    requests = plan(case, provider, voice)
    if live is not (caps.source == "live"):
        raise PlanError("Live generation requires explicit opt-in and a live provider.")
    if cache is not None:
        if storage and storage != cache.root:
            raise PlanError("Conflicting cache and storage paths.")
        storage = cache.root
    reused = [cache.lookup(caps, r) if cache else None for r in requests]
    if retry and revise:
        raise PlanError("Choose retry or revision, not both.")
    single = retry or revise
    if single:
        target, previous = single
        if target not in ("A", "B") or not caps.allow_playback:
            raise PlanError("Invalid retry.")
        for label, take, request in zip("AB", (previous.a, previous.b), requests, strict=True):
            meta = take.metadata
            if (meta.source != caps.source or meta.provider != caps.provider
                    or meta.request.dialogue != request.dialogue or meta.request.voice != request.voice):
                raise PlanError("The script, voice and provider must stay fixed.")
            if revise and label == target:
                if not take.audio or meta.request == request:
                    raise PlanError("Change the test frequency before revising this take.")
            elif (meta.request != request or meta.case_id != case.id or (label == target and take.audio)):
                raise PlanError("Keep the reference take unchanged.")
    if live and not all(reused) and (not settings.api_key or not settings.api_key.get_secret_value().strip()):
        raise PlanError("Missing SARVAM_API_KEY.")
    if not caps.allow_playback and not (caps.allow_storage and storage):
        raise PlanError("No permitted output path.")

    attempts = 0
    takes = []
    storage_errors = []
    stop = None
    hits = []
    for label, request, prior in zip("AB", requests, reused, strict=True):
        if only and label != only:
            takes.append(AudioTake(metadata=GenerationMetadata(
                case_id=case.id, take=label, provider=caps.provider, request=request,
                source=caps.source, latency_ms=0, status="skipped", error="outside current slot")))
            continue
        if single and label != target:
            takes.append(getattr(previous, label.lower()))
            continue
        if prior:
            # The immutable original keeps its provider provenance and latency.
            metadata = prior.metadata.model_copy(update={"case_id": case.id, "take": label})
            takes.append(AudioTake(metadata=metadata, audio=prior.audio))
            hits.append(label)
            continue
        if live and attempts >= settings.call_budget:
            stop = stop or "call budget exhausted"
        audio, error, latency = None, stop, 0.0
        status = "skipped"
        if not stop:
            attempts += int(live)
            start = perf_counter()
            try:
                async with asyncio.timeout(settings.timeout_seconds):
                    payload = await provider.synthesize(request, settings.api_key if live else None)
                validate_wav(payload)
                audio, status = payload, "success"
            except ReservationDenied:
                attempts -= int(live)
                error = stop = "validation budget blocked"
            except Exception as exc:
                status, error = "failed", safe_failure(exc)
                if error in {"authentication denied", "rate limited", "quota exhausted"}:
                    stop = error
            latency = (perf_counter() - start) * 1000
        meta = GenerationMetadata(
            case_id=case.id, take=label, provider=caps.provider, request=request,
            source=caps.source, latency_ms=latency, status=status, error=error,
            audio_ref=uuid4() if audio else None,
        )
        take = AudioTake(metadata=meta, audio=audio)
        takes.append(take)
        try:
            if storage and caps.allow_storage:
                save(take, caps, storage)
            if cache:
                cache.remember(caps, take)
        except OSError:
            storage_errors.append(label)
    return GenerationResult(
        pair=AudioPair(a=takes[0], b=takes[1]), live_attempts=attempts,
        storage_errors=tuple(storage_errors), cache_hits=tuple(hits),
    )
