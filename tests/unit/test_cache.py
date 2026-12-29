import asyncio

import pytest

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.cache import AudioCache, cache_key
from bhaava.services.generation import generate
from bhaava.services.validation import plan
from bhaava.utils.audio import tone


class Counter(Fixture):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.fail = set()

    async def synthesize(self, request, key):
        self.calls.append(request)
        if request.direction.value in self.fail:
            raise TimeoutError
        return await super().synthesize(request, key)


def render(case, provider, cache, **kwargs):
    return asyncio.run(generate(case, provider, Settings(), cache=cache, **kwargs))


def test_request_identity(case):
    caps = Fixture.capabilities
    a, b = plan(case, Fixture())
    identity = cache_key(caps, a)
    assert identity == cache_key(caps, a)
    assert identity != cache_key(caps, b)
    for change in (dict(provider="new"), dict(source="live")):
        assert identity != cache_key(caps.model_copy(update=change), a)
    for change in (dict(model_version="v2"), dict(speaker="new"),
                   dict(language="Malayalam"), dict(audio_format="other")):
        v = a.voice.model_copy(update=change)
        assert identity != cache_key(caps, a.model_copy(update={"voice": v}))


def test_memory_count_and_edits(case):
    provider, cache = Counter(), AudioCache()
    first = render(case, provider, cache)
    assert len(provider.calls) == 2
    assert render(case, provider, cache).cache_hits == ("A", "B")
    provider.frequencies = ("550", "660")
    next_pair = render(case, provider, cache)
    assert next_pair.cache_hits == ("B",) and len(provider.calls) == 3
    assert next_pair.pair.b.metadata == first.pair.b.metadata
    assert not render(case.model_copy(update={"text": "You made it!"}), provider, cache).cache_hits
    assert len(provider.calls) == 5


@pytest.mark.parametrize("damage", ["missing", "truncated", "other wav", "bad index"])
def test_disk_cache(case, tmp_path, damage):
    provider = Counter()
    result = render(case, provider, AudioCache(tmp_path))
    assert not result.storage_errors
    assert render(case, provider, AudioCache(tmp_path)).cache_hits == ("A", "B")
    meta = result.pair.a.metadata
    path = tmp_path / "audio" / f"{meta.audio_ref}.wav"
    if damage == "missing":
        path.unlink()
    elif damage == "bad index":
        (tmp_path / "cache" / cache_key(provider.capabilities, meta.request)).write_bytes(b"!")
    else:
        path.write_bytes(tone(880) if damage == "other wav" else b"RIFF")
    assert render(case, provider, AudioCache(tmp_path)).cache_hits == ("B",)
    assert len(provider.calls) == 3


def test_restricted_cache(case, tmp_path):
    provider = Counter()
    provider.capabilities = provider.capabilities.model_copy(update={"allow_storage": False})
    cache = AudioCache(tmp_path)
    render(case, provider, cache)
    assert render(case, provider, cache).cache_hits == ("A", "B")
    assert not list(tmp_path.iterdir())
    provider.capabilities = provider.capabilities.model_copy(update={"allow_playback": False})
    with pytest.raises(PlanError):
        render(case, provider, cache)


@pytest.mark.parametrize("both", [False, True])
def test_targeted_retry(case, both):
    provider = Counter()
    provider.fail = {"660", "440"} if both else {"660"}
    cache = AudioCache()
    previous = render(case, provider, cache).pair
    provider.fail.clear()
    new = render(case, provider, cache, retry=("B", previous)).pair
    assert new.a == previous.a and new.b.audio and len(provider.calls) == 3
    with pytest.raises(PlanError):
        render(case, provider, cache, retry=("B", new))
