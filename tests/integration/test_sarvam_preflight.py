import asyncio
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from pydantic import SecretStr

from bhaava.core.config import Settings
from bhaava.core.exceptions import PlanError
from bhaava.preflight import main
from bhaava.providers.flash import BulbulFlash
from bhaava.services import credits
from bhaava.services.credits import ASR, CHAT, CONTEXT, FLASH, CreditBudget, Limits, estimate
from bhaava.services.directions import DirectionService, ModelReply, example
from bhaava.services.generation import generate
from bhaava.services.transcripts import TranscriptService, TranscriptionConfig
from bhaava.services.validation import load_cases, plan
from bhaava.utils.audio import tone


@pytest.fixture
def budget(monkeypatch):
    monkeypatch.setattr(credits, "RATE_EXPIRY", date.max)
    return CreditBudget(Limits(tts=2, chat=1, asr=2, max_paise=200), approved=True)


def test_preflight_only(monkeypatch, capsys):
    assert main([]) == 0
    assert "missing" in capsys.readouterr().out
    monkeypatch.setenv("SARVAM_API_KEY", "private-placeholder")
    assert main([]) == 0
    pro = capsys.readouterr().out
    assert "Speech price N/A" in pro and "simran" not in pro
    assert main(["--model", "flash"]) == 0
    flash = capsys.readouterr().out
    assert "present" in flash and "₹0.024000" in flash
    assert "private-placeholder" not in pro + flash
    assert main(["--model", "flash", "--takes", "2", "--directions", "--transcribe"]) == 0
    assert "₹1.869200" in capsys.readouterr().out
    monkeypatch.setenv("BHAAVA_CALL_BUDGET", "invalid")
    assert main([]) == 2
    with pytest.raises(SystemExit):
        main(["--live"])


def test_deny_by_default_and_expired_pricing(budget, monkeypatch):
    with pytest.raises(credits.ReservationDenied):
        credits.reserve_sdk(object(), None, CHAT, CONTEXT)
    for ledger in (CreditBudget(Limits()), CreditBudget(Limits(tts=1, max_paise=3)),
                   CreditBudget(Limits(tts=1, max_paise=2), approved=True)):
        with pytest.raises(PlanError):
            ledger.reserve(FLASH, 12)
        assert ledger.reserved_micro_inr == 0
    for model, units in (("unknown", 1), (ASR, 31), (CHAT, 1), (FLASH, 0), (FLASH, True)):
        with pytest.raises(PlanError):
            budget.reserve(model, units)
    monkeypatch.setattr(credits, "RATE_EXPIRY", date.min)
    with pytest.raises(PlanError):
        budget.reserve(FLASH, 12)
    assert not budget.reserved_micro_inr


def test_independent_caps_and_atomic_reservations(budget):
    def attempt(_):
        try:
            budget.reserve(FLASH, 12)
            return 1
        except PlanError:
            return 0
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(attempt, range(10))) == 2
    budget.reserve(CHAT, CONTEXT)
    budget.reserve(ASR, 30)
    budget.reserve(ASR, 30)
    assert budget.reserved_micro_inr == 1_869_200
    assert estimate(ASR, 1) == 8167
    with pytest.raises(PlanError):
        budget.reserve(CHAT, CONTEXT)


def test_flash_is_opt_in_and_separate(case, budget):
    flash = BulbulFlash(None, budget)
    assert not flash.capabilities.allow_playback and not flash.capabilities.allow_storage
    assert not flash.capabilities.allow_transcription and not flash.capabilities.allow_export
    for cid in ("ML01", "MX01"):
        with pytest.raises(PlanError):
            plan(load_cases()[cid], flash)
    with pytest.raises(PlanError):
        flash.payload(plan(load_cases()["EN02"], flash)[0])
    a, b = [flash.payload(r) for r in plan(case, flash)]
    assert {k for k in a if a[k] != b[k]} == {"pace"}
    assert a["model"] == FLASH and a["text"] == case.text


@pytest.mark.parametrize("status", [200, 402, 429, 503])
def test_real_sdk_flash_transport_without_network(case, budget, status):
    sdk = pytest.importorskip("sarvamai")
    httpx = pytest.importorskip("httpx")
    sent = []

    def handle(request):
        assert request.url.path == "/text-to-speech"
        assert request.headers["api-subscription-key"] == "offline-only"
        sent.append(json.loads(request.content))
        return httpx.Response(status, json={"audios": [base64.b64encode(tone(440)).decode()]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False) as http:
            client = sdk.AsyncSarvamAI(api_subscription_key="offline-only", httpx_client=http,
                                       follow_redirects=False)
            flash = BulbulFlash(client, budget, allow_playback=True)
            return await generate(case, flash, Settings(api_key="offline-only", call_budget=2), live=True)

    result = asyncio.run(run())
    assert len(sent) == result.live_attempts == (2 if status == 200 else 1)
    assert all(r["model"] == FLASH and r["speaker"] == "simran_en_customer" for r in sent)
    assert budget.reserved_micro_inr == len(sent)*24_000
    if status == 200:
        assert result.pair.a.audio == tone(440)
    else:
        assert not result.pair.a.audio and result.pair.b.metadata.status == "skipped"
        assert result.pair.a.metadata.error == {402: "quota exhausted", 429: "rate limited",
                                               503: "provider failure"}[status]
        with pytest.raises(PlanError):
            budget.reserve(ASR, 1)


def test_shared_spend_cap_and_no_dispatch_on_denial(case, monkeypatch):
    monkeypatch.setattr(credits, "RATE_EXPIRY", date.max)
    ledger = CreditBudget(Limits(asr=1, tts=2, max_paise=3), approved=True)
    ledger.reserve(ASR, 1)
    flash = BulbulFlash(object(), ledger, allow_playback=True)
    result = asyncio.run(generate(case, flash, Settings(api_key="offline-only", call_budget=2), live=True))
    assert result.live_attempts == 0 and result.pair.a.metadata.status == "skipped"
    assert ledger.counts[FLASH] == 0 and ledger.reserved_micro_inr == 8167


def test_real_sdk_chat_and_stt_serialization(case, budget):
    sdk = pytest.importorskip("sarvamai")
    httpx = pytest.importorskip("httpx")
    sent = []
    note = example("delay", case.text)

    def handle(request):
        sent.append(request.url.path)
        assert request.headers["api-subscription-key"] == "offline-only"
        if request.url.path == "/v2/chat/completions":
            payload = json.loads(request.content)
            assert payload["model"] == CHAT and payload["max_tokens"] == 2048
            schema = payload["response_format"]["json_schema"]
            assert schema["strict"] and schema["schema"] == ModelReply.model_json_schema()
            msg = dict(role="assistant", content=ModelReply(a=note, b=note).model_dump_json())
            return httpx.Response(200, json=dict(id="offline", created=0, model=CHAT,
                choices=[dict(index=0, finish_reason="stop", message=msg)]))
        assert request.url.path == "/speech-to-text"
        assert all(part in request.content for part in (b"saaras:v4", b"verbatim", b"en-IN", b"take.wav"))
        return httpx.Response(200, json={"transcript": case.text})

    with httpx.Client(transport=httpx.MockTransport(handle), trust_env=False) as http:
        client = sdk.SarvamAI(api_subscription_key="offline-only", httpx_client=http, follow_redirects=False)
        from bhaava.providers.fixture import Fixture
        service = DirectionService()
        args = (case.text, (case.a[1], case.b[1]), Fixture.capabilities)
        options = dict(client=client, key=SecretStr("offline-only"))
        with pytest.raises(PlanError):
            service.suggest(*args, model=CHAT, **options)
        assert not sent
        service.suggest(*args, model=CHAT, budget=budget, **options)
        service.suggest(*args, model=CHAT, budget=budget, **options)
        # Test-only metadata; the injected HTTP transport cannot leave this process.
        take = asyncio.run(generate(case, Fixture(), Settings())).pair.a
        fields = {"source": "live", "provider": "isolated mock"}
        caps = Fixture.capabilities.model_copy(update={**fields, "allow_transcription": True})
        fake = take.model_copy(update={"metadata": take.metadata.model_copy(update=fields)})
        check = TranscriptService()
        cfg = TranscriptionConfig(language_code="en-IN")
        for _ in range(2):
            assert check.check(fake, caps, cfg, budget=budget, **options).wer == 0
        assert sent == ["/v2/chat/completions", "/speech-to-text"]
        assert budget.reserved_micro_inr == estimate(CHAT, CONTEXT) + estimate(ASR, 1)
