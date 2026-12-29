"""Local word alignment and separately gated Saaras SDK boundary."""
import unicodedata
import wave
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from io import BytesIO
from typing import Literal

from pydantic import SecretStr

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import AudioTake, ProviderCapabilities, Record
from bhaava.utils.audio import validate_wav
from bhaava.services.credits import CreditBudget, reserve_sdk


class Review(StrEnum):
    PENDING = "Pending review"
    CONFIRMED = "Confirmed speech error"
    ACCEPTABLE = "Acceptable variation"
    ASR = "Transcription error"
    UNCERTAIN = "Uncertain"


class Edit(Record):
    kind: Literal["match", "substitution", "deletion", "insertion"]
    expected: str
    heard: str

    @property
    def sensitive(self):
        for word in (self.expected, self.heard):
            value = word.casefold().replace("’", "'")
            if (value in {"not", "no", "never", "cannot", "വേണ്ട", "അല്ല", "ഇല്ല"}
                    or value.endswith(("n't", "ില്ല", "ല്ല")) or any(c.isdigit() for c in value)):
                return self.kind != "match"
        return False


class Alignment(Record):
    original: str
    transcript: str
    reference_words: tuple[str, ...]
    transcript_words: tuple[str, ...]
    edits: tuple[Edit, ...]

    @property
    def counts(self):
        return {k: sum(e.kind == k for e in self.edits)
                for k in ("substitution", "deletion", "insertion")}

    @property
    def wer(self):
        n = len(self.reference_words)
        return sum(self.counts.values()) / n if n else None

    @property
    def cer(self):
        """NFC code points, including normalized inter-word spaces."""
        return self._cer(" ".join(self.reference_words), " ".join(self.transcript_words))

    @property
    def raw_cer(self):
        return self._cer(self.original, self.transcript)

    @property
    def raw_wer(self):
        return _align(self.original, self.transcript, tuple(self.original.split()),
                      tuple(self.transcript.split())).wer

    @staticmethod
    def _cer(ref, hyp):
        if not ref or len(ref)*len(hyp) > 10_000_000:
            return None
        row = list(range(len(hyp)+1))
        for i, a in enumerate(ref, 1):
            prev, row = row, [i]
            for j, b in enumerate(hyp, 1):
                row.append(min(prev[j]+1, row[-1]+1, prev[j-1]+(a != b)))
        return row[-1]/len(ref)


def words(text: str, fold_case: bool) -> tuple[str, ...]:
    text = unicodedata.normalize("NFC", text)
    if fold_case:
        text = text.casefold()
    # Preserve apostrophes, decimal points, signs, joiners and combining marks.
    tokens = []
    for token in text.split():
        value = token.strip(',;:!?"“”।…').rstrip(".")
        if not (value.startswith(".") and value[1:2].isdigit()):
            value = value.lstrip(".")
        if value:
            tokens.append(value)
    return tuple(tokens)


def align(original: str, transcript: str, *, fold_case: bool = True) -> Alignment:
    ref, hyp = words(original, fold_case), words(transcript, fold_case)
    return _align(original, transcript, ref, hyp)


def _align(original, transcript, ref, hyp):
    n, m = len(ref), len(hyp)
    if (n + 1) * (m + 1) > 1_000_000 or max(n, m) > 4096:
        raise PlanError("Use a shorter dialogue for local alignment.")
    # Unit-cost Levenshtein matrix. Backtrack diagonals first for stable ties.
    distance = [list(range(m + 1))]
    for i, expected in enumerate(ref, 1):
        prev = distance[-1]
        row = [i]
        for j, heard in enumerate(hyp, 1):
            row.append(min(prev[j-1] + (expected != heard), prev[j]+1, row[-1]+1))
        distance.append(row)
    edits = []
    i, j = n, m
    while i or j:
        if i and j and distance[i][j] == distance[i-1][j-1] + (ref[i-1] != hyp[j-1]):
            i, j = i-1, j-1
            edit = Edit(kind="match" if ref[i] == hyp[j] else "substitution",
                        expected=ref[i], heard=hyp[j])
        elif i and distance[i][j] == distance[i-1][j] + 1:
            i -= 1
            edit = Edit(kind="deletion", expected=ref[i], heard="")
        else:
            j -= 1
            edit = Edit(kind="insertion", expected="", heard=hyp[j])
        edits.append(edit)
    return Alignment(original=original, transcript=transcript, reference_words=ref,
                     transcript_words=hyp, edits=tuple(reversed(edits)))


ASRLanguage = Literal["unknown", "hi-IN", "bn-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN",
                      "pa-IN", "ta-IN", "te-IN", "en-IN", "gu-IN", "as-IN", "ur-IN",
                      "ne-IN", "kok-IN", "ks-IN", "sd-IN", "sa-IN", "sat-IN", "mni-IN",
                      "brx-IN", "mai-IN", "doi-IN"]


class TranscriptionConfig(Record):
    model: Literal["saaras:v4"] = "saaras:v4"
    language_code: ASRLanguage
    mode: Literal["verbatim"] = "verbatim"


@dataclass
class TranscriptService:
    cache: dict = field(default_factory=dict)
    hits: int = 0
    requests: int = 0

    def check(self, take: AudioTake, caps: ProviderCapabilities, config: TranscriptionConfig,
              *, client=None, key: SecretStr | None = None, budget: CreditBudget | None = None) -> Alignment:
        m = take.metadata
        if (m.source != "live" or caps.source != "live" or caps.provider != m.provider
                or not caps.allow_transcription or caps.unavailable_reason or not take.audio):
            raise PlanError("Only authorized speech is eligible for transcription.")
        return self.check_audio(take.audio, m.request.dialogue.text, config, key=key, client=client, budget=budget)

    def check_audio(self, audio, original, config, *, client, key, budget):
        """Transcribe integrity-checked speech for a permission-checked caller."""
        validate_wav(audio)
        with wave.open(BytesIO(audio)) as wav:
            if wav.getnframes() > wav.getframerate() * 30:
                raise PlanError("Saaras REST input exceeds 30 seconds.")
            seconds = (wav.getnframes() + wav.getframerate() - 1) // wav.getframerate()
        identity = (sha256(audio).digest(), config, budget)
        if identity in self.cache:
            self.hits += 1
            raw = self.cache[identity]
        else:
            if client is None or not key or not key.get_secret_value().strip():
                raise PlanError("Saaras unavailable. Review the recording by ear.")
            stream = BytesIO(audio)
            stream.name = "take.wav"
            reserve_sdk(client, budget, config.model, seconds)
            self.requests += 1
            try:
                raw = client.speech_to_text.transcribe(
                    file=stream, **config.model_dump(),
                    request_options={"max_retries": 0, "timeout_in_seconds": 15}).transcript
            except Exception:
                if budget:
                    budget.stop()
                raise PlanError("Transcription failed. The take is still playable.") from None
            if not isinstance(raw, str) or not raw.strip() or len(raw) > 16384:
                if budget:
                    budget.stop()
                raise PlanError("No usable transcript returned.")
            self.cache[identity] = raw
        return align(original, raw)
