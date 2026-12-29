"""Private speech experiments. Separate from fixture projects, caches and scores."""
import json
import random
import re
import sqlite3
import wave
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from uuid import uuid4

import httpx
from pydantic import SecretStr

from bhaava.core.exceptions import PlanError, InvalidAudio
from bhaava.providers.expressive import EMOTIONS, Expressive, Script, credential
from bhaava.services.acoustics import analyze, MEASURES
from bhaava.services.credits import ASR, CHAT, CONTEXT, CreditBudget, Limits
from bhaava.services.directions import DirectionService
from bhaava.services.ledger import fingerprint
from bhaava.services.transcripts import Review, TranscriptService, TranscriptionConfig
from bhaava.utils.audio import validate_wav

CONTRASTS = (("happy", "angry"), ("happy", "sad"), ("fear", "whisper"),
             ("neutral", "happy"), ("confused", "angry"))
EXAMPLES = {"English": ("en-IN", "You came back."), "Malayalam": ("ml-IN", "നീ വന്നല്ലോ.")}
VALIDATION_SCENE = "Show a joyful reunion versus an angry confrontation."


@contextmanager
def sdk(transport=None):
    try:
        if version("sarvamai") != "0.1.54a1":
            raise ImportError
        from sarvamai import SarvamAI
    except ImportError:
        raise PlanError("Install requirements-sarvam.txt.") from None
    key = credential()
    with httpx.Client(transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
                      trust_env=False, timeout=15, follow_redirects=False) as http:
        client = SarvamAI(api_subscription_key=key, httpx_client=http, follow_redirects=False)
        yield client, SecretStr(key)


def transcript(ledger, audio, script, transport=None, *, language_code=None):
    cfg = TranscriptionConfig(language_code=language_code or script.language_code)
    validate_wav(audio)
    with wave.open(BytesIO(audio)) as wav:
        rate, frames = wav.getframerate(), wav.getnframes()
        if frames > rate*30:
            raise PlanError("Saaras REST input exceeds 30 seconds.")
        seconds = (frames+rate-1)//rate
    identity = fingerprint([ASR, sha256(audio).hexdigest()])
    with sdk(transport) as (client, key):
        with ledger.attempt(ASR, seconds, identity, {}):
            budget = CreditBudget(Limits(asr=1, max_paise=200), approved=True)
            diff = TranscriptService().check_audio(audio, script.original, cfg, key=key, client=client, budget=budget)
            return dict(transcript=diff.transcript, wer=diff.wer, cer=diff.cer, language=cfg.language_code,
                        differences=[e.model_dump() for e in diff.edits if e.kind != "match"])


def check_audio(row):
    if row["source"] != "live" or row["digest"] != sha256(row["audio"]).hexdigest():
        raise PlanError("Recording provenance or integrity check failed.")
    validate_wav(row["audio"])


class Study:
    def __init__(self, ledger, transport=None):
        self.ledger = ledger
        self.db = ledger.db
        self.name = ledger.name
        self.transport = transport
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS clips(
                id TEXT PRIMARY KEY, experiment TEXT, case_id TEXT, slot TEXT, parent TEXT,
                script TEXT, audio BLOB, digest TEXT, source TEXT CHECK(source='live'),
                identity TEXT, latency REAL, measures TEXT, review TEXT,
                UNIQUE(experiment,identity));
            CREATE TABLE IF NOT EXISTS keepers(experiment TEXT,case_id TEXT,id TEXT,
                PRIMARY KEY(experiment,case_id));
            CREATE TABLE IF NOT EXISTS active_clips(experiment TEXT,case_id TEXT,slot TEXT,id TEXT,
                PRIMARY KEY(experiment,case_id,slot));
            CREATE TABLE IF NOT EXISTS votes(experiment TEXT,case_id TEXT,participant TEXT,
                task TEXT, result TEXT, PRIMARY KEY(experiment,case_id,participant,task));
        """)

    def suggest(self, dialogue, scene):
        if not scene.strip() or len(scene) > 2000 or not dialogue.strip() or len(dialogue) > 500:
            raise PlanError("Enter a short scene and dialogue.")
        with sdk(self.transport) as (client, _):
            with self.ledger.attempt(CHAT, CONTEXT, fingerprint([CHAT, dialogue, scene]), {}):
                budget = CreditBudget(Limits(chat=1, max_paise=200), approved=True)
                return DirectionService().contrast(dialogue, scene, client, budget)

    def verify(self, row, *, language_code=None):
        check_audio(row)
        if row["review"]:
            return json.loads(row["review"])
        review = transcript(self.ledger, row["audio"], Script.model_validate_json(row["script"]), self.transport,
                            language_code=language_code)
        with self.db:
            self.db.execute("UPDATE clips SET review=? WHERE id=? AND review IS NULL",
                            (json.dumps(review), row["id"]))
        return review

    def review(self, row, decision):
        if not row["review"] or not isinstance(decision, Review):
            raise PlanError("A transcript and a review category are required.")
        review = json.loads(row["review"])
        review["human_review"] = decision.value
        with self.db:
            self.db.execute("UPDATE clips SET review=? WHERE id=? AND experiment=?",
                            (json.dumps(review), row["id"], self.name))

    def rows(self, case_id):
        rows = self.db.execute("SELECT * FROM clips WHERE experiment=? AND case_id=? ORDER BY rowid",
                               (self.name, case_id)).fetchall()
        for row in rows:
            check_audio(row)
        return rows

    def active(self, versions):
        last = versions[-1]
        saved = self.db.execute("SELECT id FROM active_clips WHERE experiment=? AND case_id=? AND slot=?",
                                (self.name, last["case_id"], last["slot"])).fetchone()
        return next((row for row in versions if saved and row["id"] == saved["id"]), last)

    def _activate(self, case_id, slot, clip_id):
        self.db.execute("INSERT OR REPLACE INTO active_clips VALUES (?,?,?,?)",
                        (self.name, case_id, slot, clip_id))

    def restore(self, row):
        check_audio(row)
        if row["experiment"] != self.name:
            raise PlanError("Recording belongs to another experiment.")
        with self.db:
            self._activate(row["case_id"], row["slot"], row["id"])

    def plan(self, case_id, pair, revise=None, controlled=True):
        a, b = pair
        if (a.original, a.language_code, a.speaker) != (b.original, b.language_code, b.speaker):
            raise PlanError("Keep dialogue, language and voice fixed.")
        if a.payload() == b.payload() or (controlled and
                (a.before, a.after, a.settings) != (b.before, b.after, b.settings)):
            raise PlanError("Choose a distinct contrast. Controlled comparisons vary only emotion.")
        rows = self.rows(case_id)
        jobs = []
        for slot, script in zip("AB", pair):
            script.payload()
            versions = [r for r in rows if r["slot"] == slot]
            active = self.active(versions) if versions else None
            if versions:
                first = Script.model_validate_json(versions[0]["script"])
                if (first.original, first.language_code, first.speaker) != (
                        script.original, script.language_code, script.speaker):
                    raise PlanError("A new script or speaker requires a new case.")
            if revise:
                if not versions or revise not in ("A", "B"):
                    raise PlanError("Generate the complete pair first.")
                if slot != revise:
                    if Script.model_validate_json(active["script"]) != script:
                        raise PlanError("Keep the other take unchanged.")
                    continue
            elif versions:
                if Script.model_validate_json(active["script"]) != script:
                    raise PlanError("Use individual regeneration for edited directions.")
                continue
            parent = active["id"] if active else None
            identity = fingerprint([script.payload(), parent])
            jobs.append((slot, script, parent, identity))
        return jobs

    def generate(self, case_id, pair, revise=None, controlled=True):
        jobs = self.plan(case_id, pair, revise, controlled)
        self.ledger.check([self.ledger.price("tts", len(s.text)) for _, s, _, _ in jobs])
        for slot, script, parent, identity in jobs:
            context = dict(case=case_id, slot=slot, controlled=controlled,
                           requested=script.model_dump(exclude={"original"}), parent=parent,
                           effective="Unverified; inspect warnings and audio")
            clip = Expressive(self.transport).render(script, self.ledger, identity, context)
            event = json.loads(next(r["details"] for r in self.ledger.history() if r["identity"] == identity))
            try:
                features = analyze(clip.audio)
                measures = {k: getattr(features, k) for k in (*MEASURES, "rate", "pauses")}
            except InvalidAudio:
                measures = {"analysis": "Outside analyzer limits"}
            with self.db:
                clip_id = uuid4().hex
                self.db.execute("INSERT INTO clips VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                                (clip_id, self.name, case_id, slot, parent, script.model_dump_json(),
                                 clip.audio, sha256(clip.audio).hexdigest(), "live", identity,
                                 event["latency_ms"], json.dumps(measures)))
                self._activate(case_id, slot, clip_id)
        return len(jobs)

    def choose(self, row):
        check_audio(row)
        if row["experiment"] != self.name:
            raise PlanError("Recording belongs to another experiment.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO keepers VALUES (?,?,?)",
                            (self.name, row["case_id"], row["id"]))

    def blind(self, case_id, participant, task):
        if not re.fullmatch("[a-f0-9]{12}", participant):
            raise PlanError("Use a random 12-character lowercase hex participant code.")
        rows = self.rows(case_id)
        tracks = [[r for r in rows if r["slot"] == s] for s in "AB"]
        if not all(tracks):
            raise PlanError("Complete the pair first.")
        if task == "identify":
            clips = [track[0] for track in tracks]
            a, b = (Script.model_validate_json(r["script"]) for r in clips)
            if a.emotion == b.emotion or a.model_copy(update={"emotion": b.emotion}) != b:
                raise PlanError("Use a controlled emotion baseline.")
        else:
            clips = tracks["AB".index(task)][-2:]
            if len(clips) != 2 or len({Script.model_validate_json(c["script"]).emotion for c in clips}) != 1:
                raise PlanError("Choose two consecutive versions with the same emotion.")
        if clips[0]["digest"] == clips[1]["digest"]:
            raise PlanError("Recordings are identical.")
        random.SystemRandom().shuffle(clips)
        return clips

    def vote(self, case_id, participant, task, clips, answers, confidence, ratings):
        choices = (*EMOTIONS, "Can't tell") if task == "identify" else ("Clip 1", "Clip 2", "Can't tell")
        if (len(answers) != (2 if task == "identify" else 1) or len(ratings) != 2
                or any(x not in choices for x in answers)
                or any(type(x) is not int or not 1 <= x <= 5 for x in [confidence, *ratings])):
            raise PlanError("Complete all ratings.")
        if {c["id"] for c in clips} != {c["id"] for c in self.blind(case_id, participant, task)}:
            raise PlanError("Recordings changed. Restart listening.")
        result = dict(order=[c["id"] for c in clips], answers=answers, confidence=confidence,
                      naturalness=ratings)
        try:
            with self.db:
                self.db.execute("INSERT INTO votes VALUES (?,?,?,?,?)",
                                (self.name, case_id, participant, task, json.dumps(result)))
        except sqlite3.IntegrityError:
            raise PlanError("Response already locked.") from None

    def summary(self, case_id):
        """Count per-clip identifications separately from per-round preferences."""
        targets = {r["id"]: Script.model_validate_json(r["script"]).emotion for r in self.rows(case_id)}
        votes = self.db.execute("SELECT participant,task,result FROM votes WHERE experiment=? AND case_id=?",
                                (self.name, case_id))
        listeners = set()
        correct = total = unsure = 0
        preferences = {}
        for participant, task, raw in votes:
            result = json.loads(raw)
            if task == "identify":
                listeners.add(participant)
                for clip, answer in zip(result["order"], result["answers"], strict=True):
                    correct += answer == targets[clip]
                    unsure += answer == "Can't tell"
                    total += 1
            else:
                choice = result["answers"][0]
                selected = choice if choice == "Can't tell" else result["order"][int(choice[-1])-1]
                preferences[selected] = preferences.get(selected, 0)+1
        return dict(identification_listeners=len(listeners), judgments=total, unsure=unsure,
                    correct=correct, recognition=correct/total if total else None,
                    preference_by_clip=preferences)
