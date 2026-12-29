import json
from pathlib import Path

from pydantic import TypeAdapter

from bhaava.core.config import ROOT
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Case, Dialogue, GenerationRequest, Voice
from bhaava.providers.base import Provider

BUCKETS = {"EN": "Indian English", "ML": "Malayalam", "MX": "Malayalam-English"}


def load_cases(path: Path = ROOT / "Bhaava-cases.json") -> dict[str, Case]:
    bank = json.loads(path.read_text(encoding="utf-8"))
    cases = TypeAdapter(list[Case]).validate_python(bank["cases"])
    expected = {f"{prefix}0{i}" for prefix in BUCKETS for i in range(1, 5)}
    if len(cases) != 12 or {c.id for c in cases} != expected or bank["version"] != 1:
        raise PlanError("Expected the original 12 unique case IDs in bank version 1.")
    if any(c.bucket != BUCKETS[c.id[:2]] for c in cases):
        raise PlanError("Case category does not match its ID.")
    return {c.id: c for c in cases}


def plan(case: Case, provider: Provider, voice: Voice | None = None) -> tuple[GenerationRequest, ...]:
    caps = provider.capabilities
    if caps.unavailable_reason:
        raise PlanError(caps.unavailable_reason)
    if voice is None:
        voice = next((v for v in caps.voices if v.language == case.bucket), None)
    if voice not in caps.voices or voice.language != case.bucket:
        raise PlanError("Unsupported model, speaker, format or language combination.")
    dialogue = Dialogue(text=case.text, language=case.bucket)
    requests = []
    for slot, scene in enumerate(case.scenes):
        direction = provider.resolve(scene.intention, slot)
        if direction not in caps.directions:
            raise PlanError("Unsupported direction.")
        requests.append(GenerationRequest(dialogue=dialogue, voice=voice, direction=direction))
    if requests[0] == requests[1]:
        raise PlanError("Identical provider inputs after resolving directions; no calls made.")
    if requests[0].direction.control != requests[1].direction.control:
        raise PlanError("Vary only one control across a pair.")
    return tuple(requests)
