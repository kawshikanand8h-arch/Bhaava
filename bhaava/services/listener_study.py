"""Invite-only, resumable judgments for the frozen four-clip comparison."""
import json
import random
import re
import sqlite3
import wave
from collections import Counter
from hashlib import sha256
from io import BytesIO
from secrets import token_hex
from typing import Literal

import numpy as np
from pydantic import Field

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Record
from bhaava.services.perception import ratings
from bhaava.services.recordings import SLOTS

OPTIONS = ("Happy", "Angry", "Unsure")
CONSENT = ("I volunteer for this private study of AI-generated speech. Bhaava stores my ratings "
           "locally under a random code. I may stop at any time; incomplete responses are excluded "
           "from the reported results. I have not heard these study clips before.")


class Judgment(Record):
    choice: Literal["Happy", "Angry", "Unsure"]
    naturalness: int = Field(strict=True, ge=1, le=5)
    pronunciation: int = Field(strict=True, ge=1, le=5)
    confidence: int = Field(strict=True, ge=1, le=5)


def listener_wav(audio):
    """Serve samples under an anonymous player without original WAV metadata."""
    target = BytesIO()
    with wave.open(BytesIO(audio), "rb") as source, wave.open(target, "wb") as output:
        output.setparams(source.getparams())
        output.writeframes(source.readframes(source.getnframes()))
    return target.getvalue()


class ListenerStudy:
    def __init__(self, archive):
        self.archive = archive
        archive._check_root()
        path = archive.root / "listening.sqlite3"
        if path.is_symlink():
            raise OSError("Unsafe listening storage.")
        path.touch(mode=0o600, exist_ok=True)
        if path.stat().st_mode & 0o077:
            raise OSError("Listening storage requires owner-only access.")
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS invites(
                token TEXT PRIMARY KEY, sequence TEXT NOT NULL, digests TEXT NOT NULL,
                consent TEXT, completed TEXT, consistency INTEGER, feedback TEXT);
            CREATE TABLE IF NOT EXISTS judgments(
                token TEXT REFERENCES invites(token), step INTEGER, answer TEXT NOT NULL,
                PRIMARY KEY(token,step));
        """)

    def invite(self):
        digests = [self.archive.get(*slot).entry.digest for slot in SLOTS]
        code = token_hex(12)
        order = random.SystemRandom().sample(range(len(SLOTS)), len(SLOTS))
        with self.db:
            self.db.execute("INSERT INTO invites(token,sequence,digests) VALUES (?,?,?)",
                            (self._token(code), json.dumps(order), json.dumps(digests)))
        return code

    @staticmethod
    def _token(code):
        if not re.fullmatch(r"[0-9a-f]{24}", code):
            raise PlanError("Enter a valid invitation code.")
        return sha256(code.encode()).hexdigest()

    def session(self, code):
        row = self.db.execute("SELECT * FROM invites WHERE token=?", (self._token(code),)).fetchone()
        if row is None:
            raise PlanError("Invitation unavailable.")
        return row

    def accept(self, code, consent):
        if consent is not True:
            raise PlanError("Consent is required.")
        row = self.session(code)
        with self.db:
            self.db.execute("UPDATE invites SET consent=COALESCE(consent, ?) WHERE token=?",
                            (CONSENT, row["token"]))

    def progress(self, code):
        row = self.session(code)
        return self.db.execute("SELECT COUNT(*) FROM judgments WHERE token=?", (row["token"],)).fetchone()[0]

    def audio(self, code, step):
        row = self.session(code)
        if not row["consent"] or row["completed"] or not 0 <= step < len(SLOTS):
            raise PlanError("Recording unavailable.")
        index = json.loads(row["sequence"])[step]
        clip = self.archive.get(*SLOTS[index])
        if clip.entry.digest != json.loads(row["digests"])[index]:
            raise PlanError("Study recording unavailable.")
        return listener_wav(clip.audio)

    def submit(self, code, step, response):
        self.audio(code, step)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.session(code)
            if row["completed"] or self.progress(code) != step:
                raise PlanError("This response is already locked.")
            self.db.execute("INSERT INTO judgments VALUES (?,?,?)",
                            (row["token"], step, response.model_dump_json()))

    def finish(self, code, consistency, feedback):
        if type(consistency) is not int or not 1 <= consistency <= 5 or len(feedback) > 500:
            raise PlanError("Complete the final rating.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.session(code)
            if row["completed"] or not row["consent"] or self.progress(code) != len(SLOTS):
                raise PlanError("Session already locked or incomplete.")
            self.db.execute("""UPDATE invites SET completed=CURRENT_TIMESTAMP, consistency=?, feedback=?
                               WHERE token=?""", (consistency, feedback.strip(), row["token"]))

    def summary(self):
        with self.db:
            self.db.execute("BEGIN")
            return self._summary()

    def _summary(self):
        rows = self.db.execute("SELECT * FROM invites WHERE consent IS NOT NULL").fetchall()
        languages = dict.fromkeys(language for language, _ in SLOTS)
        counts = {group: Counter() for group in ("Overall", *languages)}
        confidence, naturalness, pronunciation, consistency = [], [], [], []
        person_scores = {group: [] for group in counts}
        participants = 0
        for row in rows:
            if not row["completed"]:
                continue
            participants += 1
            consistency.append(row["consistency"])
            order = json.loads(row["sequence"])
            person = {group: [] for group in counts}
            for step, raw in self.db.execute("SELECT step,answer FROM judgments WHERE token=?", (row["token"],)):
                language, target = SLOTS[order[step]]
                answer = Judgment.model_validate_json(raw)
                for group in ("Overall", language):
                    counts[group][target.title(), answer.choice] += 1
                    person[group].append(float(answer.choice == target.title()))
                confidence.append(answer.confidence)
                naturalness.append(answer.naturalness)
                pronunciation.append(answer.pronunciation)
            for group, scores in person.items():
                if scores:
                    person_scores[group].append(float(np.mean(scores)))
        groups = {}
        for name, matrix in counts.items():
            n = sum(matrix.values())
            correct = sum(matrix[label, label] for label in OPTIONS[:2])
            groups[name] = dict(judgments=n, correct=correct, accuracy=correct/n if n else None,
                                confusion={t: {a: matrix[t, a] for a in OPTIONS} for t in OPTIONS[:2]})
            scores = person_scores[name]
            interval = None
            if len(scores) >= 10 and min(scores) != max(scores):
                sampled = np.random.default_rng(762).choice(scores, size=(5000, len(scores)), replace=True)
                interval = tuple(map(float, np.quantile(sampled.mean(axis=1), [.025, .975])))
            groups[name]["interval"] = interval
        return dict(participants=participants, incomplete=len(rows)-participants, groups=groups,
                    confidence=ratings(confidence), naturalness=ratings(naturalness),
                    pronunciation=ratings(pronunciation), consistency=ratings(consistency))
