import asyncio

import pytest

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import GenerationMetadata, ProviderCapabilities
from bhaava.providers.fixture import Fixture
from bhaava.services.audio_storage import save
from bhaava.services.generation import generate
from bhaava.services.validation import load_cases
from bhaava.utils.audio import tone


class SimulatedTransport(Fixture):
    """Exercise live-only guards locally. No socket or real provider."""
    capabilities = Fixture.capabilities.model_copy(update={
        "provider": "simulated", "source": "live", "allow_storage": False,
    })

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    async def synthesize(self, request, key):
        self.calls.append(request)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        if response == "delay":
            await asyncio.sleep(1)
        return response


def simulate(case, provider, budget=2, **kwargs):
    settings = Settings(api_key="test-only", call_budget=budget, timeout_seconds=0.05)
    return asyncio.run(generate(case, provider, settings, live=True, **kwargs))


def test_guardrails(case):
    transport = SimulatedTransport()
    with pytest.raises(PlanError, match="opt-in"):
        asyncio.run(generate(case, transport, Settings()))
    with pytest.raises(PlanError, match="Missing"):
        asyncio.run(generate(case, transport, Settings(), live=True))
    transport.resolve = lambda *_: transport.capabilities.directions[0]
    with pytest.raises(PlanError, match="Identical"):
        simulate(case, transport)
    assert not transport.calls


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_call_budget(case, budget):
    provider = SimulatedTransport(tone(440), tone(660))
    result = simulate(case, provider, budget)
    assert len(provider.calls) == result.live_attempts == budget
    assert bool(result.pair.a.audio) == (budget >= 1)
    assert bool(result.pair.b.audio) == (budget == 2)


@pytest.mark.parametrize("code,expected", [(401, "authentication denied"), (403, "authentication denied"),
                                           (402, "quota exhausted"), (429, "rate limited")])
def test_stop_on_fatal_response(case, code, expected):
    error = RuntimeError("private response")
    error.status_code = code
    provider = SimulatedTransport(error)
    result = simulate(case, provider)
    assert result.pair.a.metadata.error == expected
    assert result.pair.b.metadata.status == "skipped"
    assert len(provider.calls) == 1


@pytest.mark.parametrize("failure,expected", [
    (b"fake", "invalid audio"), (RuntimeError("test-only"), "provider failure"),
    ("delay", "timeout"),
])
def test_keep_first_success_on_failure(case, tmp_path, failure, expected):
    provider = SimulatedTransport(tone(440), failure)
    provider.capabilities = provider.capabilities.model_copy(update={"allow_storage": True})
    result = simulate(case, provider, storage=tmp_path)
    a, b = result.pair.a, result.pair.b
    assert a.audio == tone(440)
    assert b.metadata.status == "failed" and expected in b.metadata.error
    assert "test-only" not in result.model_dump_json()
    assert len(list((tmp_path / "audio").iterdir())) == 1
    assert len(list((tmp_path / "runs").iterdir())) == 2
    assert result.live_attempts == 2


def test_no_storage_by_default(case, tmp_path):
    provider = SimulatedTransport(tone(440), tone(660))
    result = simulate(case, provider, storage=tmp_path)
    assert result.pair.b.audio and not list(tmp_path.iterdir())
    assert not ProviderCapabilities(provider="unknown", source="live").allow_storage
    with pytest.raises(PermissionError):
        save(result.pair.a, provider.capabilities, tmp_path)
    provider.capabilities = provider.capabilities.model_copy(update={"allow_playback": False})
    with pytest.raises(PlanError, match="permitted"):
        simulate(case, provider)
    assert len(provider.calls) == 2


def test_failed_first_take_does_not_discard_second(case):
    provider = SimulatedTransport(b"broken", tone(660))
    result = simulate(case, provider)
    assert result.pair.a.metadata.error == "invalid audio"
    assert result.pair.b.audio == tone(660)
    assert result.live_attempts == 2


def test_private_artifacts(tmp_path):
    case = load_cases()["ML01"]
    result = asyncio.run(generate(case, Fixture(), Settings(), storage=tmp_path))
    a, b = result.pair.a, result.pair.b
    assert not result.storage_errors and not result.live_attempts
    assert a.audio != b.audio and a.audio == tone(440)
    assert a.metadata.take_id != b.metadata.take_id
    for take in (a, b):
        meta = take.metadata
        assert meta.source == "fixture"
        clip = tmp_path / "audio" / f"{meta.audio_ref}.wav"
        record = tmp_path / "runs" / f"{meta.take_id}.json"
        assert clip.read_bytes() == take.audio
        assert clip.stat().st_mode & 0o077 == record.stat().st_mode & 0o077 == 0
        assert GenerationMetadata.model_validate_json(record.read_bytes()) == meta
        assert "നീ വന്നല്ലോ." in record.read_text()
        with pytest.raises(FileExistsError):
            save(take, Fixture.capabilities, tmp_path)
        assert clip.read_bytes() == take.audio


def test_unsafe_directory(case, tmp_path):
    tmp_path.chmod(0o755)
    result = asyncio.run(generate(case, Fixture(), Settings(), storage=tmp_path))
    assert result.storage_errors == ("A", "B")
    assert not list(tmp_path.iterdir()) and result.pair.a.audio
