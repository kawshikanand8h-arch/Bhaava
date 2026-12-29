"""Closed script grammar and a single-attempt WAV REST adapter."""
import base64
import os
import re
import wave
from dataclasses import dataclass
from io import BytesIO
from typing import Literal, get_args

import httpx
from pydantic import Field, model_validator

from bhaava.core.config import ROOT
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Record
from bhaava.services.audio_storage import read_private
from bhaava.utils.audio import validate_wav

LABEL = "Sarvam's latest TTS model"
Emotion = Literal["neutral", "happy", "sad", "angry", "fear", "confused", "lust", "whisper", "shout"]
Sound = Literal["LAUGH", "CRY", "SIGH", "COUGH"]
Speaker = Literal["aparna_en_companion", "chandrika_en_stories", "neha_en_latenight",
                  "shubh_en_narration", "varun_en_suspense", "ishita_enhi_companion"]
Language = Literal["en-IN", "ml-IN", "hi-IN", "bn-IN", "ta-IN", "te-IN", "gu-IN",
                   "kn-IN", "mr-IN", "pa-IN", "od-IN"]
Rate = Literal[8000, 16000, 22050, 24000, 32000, 44100, 48000]
SOUNDS = get_args(Sound)
EMOTIONS = get_args(Emotion)


class Settings(Record):
    pace: float = Field(default=1., strict=True, ge=.5, le=2.)
    pitch: float = Field(default=0., strict=True, ge=-.5, le=.5)
    loudness: float = Field(default=1., strict=True, ge=.1, le=2.5)
    speech_sample_rate: Rate = 22050
    output_audio_codec: Literal["wav", "mp3", "aac", "flac", "opus", "linear16", "mulaw", "alaw"] = "wav"

    @model_validator(mode="after")
    def codec(self):
        if self.output_audio_codec == "opus" and self.speech_sample_rate == 22050:
            raise ValueError("Opus needs a non-default rate.")
        return self


class Script(Record):
    original: str = Field(min_length=1, max_length=500)
    speaker: Speaker = "aparna_en_companion"
    language_code: Language = "en-IN"
    emotion: Emotion = "neutral"
    before: Sound | None = None
    after: Sound | None = None
    settings: Settings = Settings()

    @property
    def text(self):
        prefix = "" if self.emotion == "neutral" else f"<{self.emotion}>"
        return (prefix + (f"[{self.before}] " if self.before else "") + self.original
                + (f" [{self.after}]" if self.after else ""))

    @model_validator(mode="after")
    def validate_script(self):
        # Tags can only be emitted by the compiler. One emotion at the start
        # and two boundary events total also bound each individual sentence.
        if (not any(c.isalnum() for c in self.original)
                or re.search(r"[<>\[\]{}()*_`#~\\|\x00-\x09\x0b-\x1f\x7f]|&(?:\w+|#\d+);", self.original)):
            raise ValueError("Plain dialogue only.")
        if self.language_code == "ml-IN" and not re.search("[അ-ൿ]", self.original):
            raise ValueError("Use native Malayalam.")
        if len(self.text) > 500:
            raise ValueError("Tagged text exceeds 500 characters.")
        return self

    def payload(self):
        if self.settings.output_audio_codec != "wav":
            raise PlanError("This recorder supports WAV only.")
        return dict(text=self.text, speaker=self.speaker, language_code=self.language_code,
                    **self.settings.model_dump())


def model_id():
    try:
        value = read_private(ROOT / "private/tts-model", 128).decode().strip()
        if re.fullmatch(r"[\w.:-]+", value) and "flash" not in value.lower():
            return value
    except (OSError, UnicodeError):
        pass
    raise PlanError("Private TTS configuration unavailable.")


def credential():
    value = os.getenv("SARVAM_API_KEY", "").strip()
    if not value or not re.fullmatch(r"[!-~]+", value):
        raise PlanError("Check SARVAM_API_KEY.")
    return value


def safe_id(value, *secrets):
    if (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value)
            and not any(s and s.casefold() in value.casefold() for s in secrets)):
        return value
    return None


def warning_category(item):
    text = str(item).casefold()
    if "quality" in text:
        return "Quality check incomplete"
    if "emotion" in text or "tag" in text:
        return "Check tag interpretation"
    return "Provider warning · review audio"


@dataclass(frozen=True)
class Clip:
    audio: bytes
    request_id: str | None
    warnings: tuple[str, ...]


ERRORS = {400: "Invalid request or unsupported settings", 401: "Authentication failed",
          402: "Quota exhausted", 403: "Authentication failed", 422: "Beta entitlement unavailable",
          429: "Rate limited", 503: "Temporary provider failure", 504: "Temporary provider failure"}


class Expressive:
    def __init__(self, transport=None):
        self.transport = transport

    def render(self, script, ledger, identity, context):
        script = Script.model_validate(script.model_dump())
        body = dict(model=model_id(), **script.payload())
        key = credential()
        with httpx.Client(timeout=90, trust_env=False, follow_redirects=False,
                          transport=self.transport or httpx.HTTPTransport(retries=0, trust_env=False)) as http:
            with ledger.attempt("tts", len(script.text), identity, context) as event:
                try:
                    res = http.post("https://api.sarvam.ai/text-to-speech", json=body,
                                    headers={"api-subscription-key": key})
                    event["status"] = res.status_code
                    event["request_id"] = safe_id(res.headers.get("x-request-id"), key, body["model"])
                    if res.status_code != 200:
                        raise PlanError(ERRORS.get(res.status_code, "Unexpected provider status"))
                    if len(res.content) > 24_000_000:
                        raise ValueError
                    raw = res.json()
                    rid = safe_id(raw.get("request_id"), key, body["model"]) or event["request_id"]
                    event["request_id"] = rid
                    warnings = raw.get("warnings", [])
                    if warnings is None:
                        warnings = []
                    if not isinstance(warnings, list) or len(warnings) > 100:
                        raise ValueError
                    event["warnings"] = tuple(map(warning_category, warnings))
                    items = raw["audios"]
                    if not isinstance(items, list) or len(items) != 1:
                        raise ValueError
                    data = base64.b64decode(items[0], validate=True)
                    validate_wav(data)
                    with wave.open(BytesIO(data)) as wav:
                        if wav.getframerate() != script.settings.speech_sample_rate:
                            raise ValueError
                    return Clip(data, rid, event["warnings"])
                except PlanError:
                    raise
                except httpx.TimeoutException:
                    raise PlanError("Timeout · reconcile usage before proceeding") from None
                except httpx.HTTPError:
                    raise PlanError("Connection failure · check usage") from None
                except Exception:
                    raise PlanError("Malformed response or invalid WAV") from None
