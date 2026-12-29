"""Frozen fixture runs. There is deliberately no live experiment executor."""
import random
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field, model_validator

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Case, GenerationMetadata, GenerationRequest, Record
from bhaava.providers.fixture import Fixture
from bhaava.services.audio_storage import private_dir, read_private, write_private
from bhaava.services.cache import AudioCache
from bhaava.services.generation import generate
from bhaava.services.validation import load_cases, plan

PRIMARY = ("EN01", "EN02", "ML01", "ML02", "MX01", "MX02")


class ExperimentConfiguration(Record):
    version: Literal[1] = 1
    seed: int = 42
    extended: bool = False
    budget: int = Field(default=12, ge=0, le=24)
    investigation_budget: int = Field(default=4, ge=0, le=4)


class ExperimentCase(Record):
    case: Case
    requests: tuple[GenerationRequest, GenerationRequest]
    order: Literal["AB", "BA"]
    target: Literal["A", "B"]


def freeze(config: ExperimentConfiguration):
    bank = load_cases()
    ids = PRIMARY + (tuple(sorted(set(bank) - set(PRIMARY))) if config.extended else ())
    rng = random.Random(config.seed)
    return tuple(ExperimentCase(case=bank[k], requests=plan(bank[k], Fixture()),
                                order=rng.choice(("AB", "BA")), target=rng.choice("AB")) for k in ids)


class ExperimentRun(Record):
    experiment_id: UUID = Field(default_factory=uuid4)
    created: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    provenance: Literal["synthetic fixture"] = "synthetic fixture"
    config: ExperimentConfiguration
    cases: tuple[ExperimentCase, ...]


class ExperimentAttempt(Record):
    revision_id: UUID = Field(default_factory=uuid4)
    recorded: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: GenerationMetadata
    cached: bool
    investigation: bool = False
    parent: UUID | None = None
    digest: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")

    @property
    def identity(self):
        m = self.metadata
        return (m.case_id, m.take, m.request.direction.value)


class ExperimentResult(Record):
    attempts: tuple[ExperimentAttempt, ...] = ()

    def first(self, identity):
        return next((a for a in self.attempts if a.identity == identity and a.metadata.status == "success"), None)


class ExperimentSummary(Record):
    successful: int
    requests: int
    hits: int
    median_ms: float | None
    missing: int


class ExperimentManifest(Record):
    schema_version: Literal[1] = 1
    run: ExperimentRun
    result: ExperimentResult = ExperimentResult()

    @model_validator(mode="after")
    def check(self):
        if self.run.cases != freeze(self.run.config):
            raise ValueError("Case bank or frozen configuration changed.")
        seen, valid, counts = set(), {}, [0, 0]
        cases = {c.case.id: c for c in self.run.cases}
        for a in self.result.attempts:
            m = a.metadata
            if (a.revision_id in seen or a.identity in valid or m.source != "fixture"
                    or m.provider != Fixture.capabilities.provider or m.case_id not in cases):
                raise ValueError("Invalid provenance or duplicate attempt.")
            seen.add(a.revision_id)
            expected = cases[m.case_id].requests["AB".index(m.take)]
            if a.investigation:
                base = valid.get((m.case_id, m.take, expected.direction.value))
                if (not base or a.parent != base.revision_id or m.request == expected
                        or m.request.direction not in Fixture.capabilities.directions):
                    raise ValueError("Invalid investigation.")
                expected = expected.model_copy(update={"direction": m.request.direction})
            if (m.request != expected or (a.cached and m.status != "success")
                    or (not a.investigation and a.parent is not None)
                    or (m.status != "success" and (m.audio_ref or a.digest or not m.error))):
                raise ValueError("Request drift.")
            if m.status == "success":
                if not a.digest or not m.audio_ref or m.error:
                    raise ValueError("Missing recording identity.")
                valid[a.identity] = a
            counts[int(a.investigation)] += int(not a.cached)
        if counts[0] > self.run.config.budget or counts[1] > self.run.config.investigation_budget:
            raise ValueError("Budget exceeded.")
        return self

    def summary(self, investigation=False):
        group = [a for a in self.result.attempts if a.investigation == investigation]
        fresh = [a for a in group if not a.cached]
        times = [a.metadata.latency_ms for a in fresh if a.metadata.status == "success"]
        hits = len(group) - len(fresh)
        missing = 0 if investigation else 2 * len(self.run.cases) - hits - len(times)
        return ExperimentSummary(successful=len(times), requests=len(fresh), hits=hits,
                                 median_ms=median(times) if times else None, missing=missing)


def new_run(config):
    return ExperimentManifest(run=ExperimentRun(config=config, cases=freeze(config)))


class ExperimentStore:
    def __init__(self, root: Path):
        self.root = root
        self.folder = root / "simulations"
        self.cache = AudioCache(self.folder)

    def _check(self, create=False):
        for path in (self.root, self.folder):
            if create:
                private_dir(path)
            elif path.is_symlink() or (path.exists() and path.stat().st_mode & 0o077):
                raise PlanError("Unsafe simulation folder.")

    def load(self, uid):
        self._check()
        uid = UUID(str(uid))
        doc = ExperimentManifest.model_validate_json(read_private(self.folder / f"{uid}.json"), strict=True)
        if doc.run.experiment_id != uid:
            raise PlanError("Run identifier mismatch.")
        return doc

    def history(self):
        self._check()
        available, rejected = [], 0
        for p in self.folder.glob("*.json"):
            try:
                available.append(self.load(p.stem))
            except (ValueError, OSError):
                rejected += 1
        return sorted(available, key=lambda d: d.run.created, reverse=True), rejected

    def checkpoint(self, doc):
        if not Fixture.capabilities.allow_storage or not Fixture.capabilities.allow_playback:
            raise PlanError("Storage unavailable.")
        self._check(create=True)
        path = self.folder / f"{doc.run.experiment_id}.json"
        exists = path.exists()
        if exists:
            prior = self.load(doc.run.experiment_id)
            if prior.run != doc.run or doc.result.attempts[:len(prior.result.attempts)] != prior.result.attempts:
                raise PlanError("Cannot replace a frozen run or its recorded attempts.")
        write_private(path, doc.model_dump_json(indent=2).encode(), replace=exists)

    async def execute(self, doc, *, retry_failures=False, investigation=None):
        """Checkpoint one slot at a time. Investigations are (case ID, slot, frequency)."""
        from hashlib import sha256

        if investigation:
            cid, label, hz = investigation
            if label not in ("A", "B") or cid not in {c.case.id for c in doc.run.cases}:
                raise PlanError("Unknown investigation case or take.")
        self.checkpoint(doc)
        for item in doc.run.cases:
            case = item.case
            for slot, base in zip("AB", item.requests):
                provider, parent = Fixture(), None
                if investigation:
                    if (case.id, slot) != (cid, label):
                        continue
                    original = doc.result.first((cid, slot, base.direction.value))
                    if not original or hz == base.direction.value:
                        raise PlanError("A successful baseline and one different setting are required.")
                    parent = original.revision_id
                    provider = Fixture((hz, "660") if slot == "A" else ("440", hz))
                request = plan(case, provider)["AB".index(slot)]
                identity = (case.id, slot, request.direction.value)
                if doc.result.first(identity):
                    continue
                if not retry_failures and any(a.identity == identity for a in doc.result.attempts):
                    continue
                config = doc.run.config
                limit = config.investigation_budget if investigation else config.budget
                if doc.summary(bool(investigation)).requests >= limit and not self.cache.lookup(provider.capabilities, request):
                    continue
                result = await generate(case, provider, Settings(), only=slot, cache=self.cache)
                take = getattr(result.pair, slot.lower())
                if result.storage_errors:
                    raise PlanError("Cannot checkpoint recording; check directory permissions.")
                attempt = ExperimentAttempt(metadata=take.metadata, cached=slot in result.cache_hits,
                                            investigation=bool(investigation), parent=parent,
                                            digest=sha256(take.audio).hexdigest() if take.audio else None)
                doc = ExperimentManifest(run=doc.run, result=ExperimentResult(
                    attempts=(*doc.result.attempts, attempt)))
                self.checkpoint(doc)
        return doc
