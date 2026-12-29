"""Durable per-experiment reservations. Commit the debit before network I/O."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from hashlib import sha256
from time import monotonic

from pydantic import Field, PositiveInt

from bhaava.core.config import ROOT
from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Record
from bhaava.services.audio_storage import private_dir, read_private
from bhaava.services.credits import ASR, CHAT, RATE_EXPIRY, estimate


class Tariff(Record):
    verified_through: date
    micro_inr_per_character: PositiveInt
    minimum_micro_inr: int = Field(ge=0)
    probe_ceiling_micro_inr: PositiveInt


def tariff():
    try:
        t = Tariff.model_validate_json(read_private(ROOT / "private/pricing.json", 1024), strict=True)
        if t.verified_through >= date.today():
            return t
    except (ValueError, OSError):
        pass
    return None


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Ledger:
    def __init__(self, experiment, *, approved=False, maximum=0, ceiling=0, root=None):
        if root is None:
            root = ROOT / "private"
        if (type(maximum) is not int or not 0 <= maximum <= 20 or type(ceiling) is not int
                or not 0 <= ceiling <= 10**9):
            raise PlanError("Invalid request or spending limit.")
        private_dir(root)
        path = root / "live.sqlite3"
        if path.is_symlink():
            raise PlanError("Unsafe ledger.")
        path.touch(mode=0o600, exist_ok=True)
        if path.stat().st_mode & 0o077:
            raise PlanError("Check ledger permissions.")
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.stop_file = root / "STOP"
        self.name = experiment
        self.maximum = maximum
        self.ceiling = ceiling
        self.approved = approved is True
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS attempts(
                experiment TEXT, identity TEXT, service TEXT, units INTEGER, cost INTEGER,
                started TEXT DEFAULT CURRENT_TIMESTAMP, outcome TEXT DEFAULT 'pending',
                context TEXT, details TEXT, PRIMARY KEY(experiment,identity));
            CREATE TABLE IF NOT EXISTS limits_by_run(
                experiment TEXT PRIMARY KEY, maximum INTEGER, ceiling INTEGER);
        """)

    def history(self):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM attempts WHERE experiment=? ORDER BY rowid", (self.name,))]

    def price(self, service, units):
        if service == "tts":
            t = tariff()
            if not t or type(units) is not int or not 1 <= units <= 500:
                raise PlanError("Verified TTS pricing required.")
            return max(t.minimum_micro_inr, t.micro_inr_per_character * units)
        if service not in (CHAT, ASR) or date.today() > RATE_EXPIRY:
            raise PlanError("Review service pricing.")
        return estimate(service, units)

    def check(self, costs):
        rows = self.history()
        if not self.approved or self.stop_file.exists():
            raise PlanError("Live execution disabled or emergency stop active.")
        if any(r["outcome"] != "ok" or r["cost"] is None for r in rows):
            raise PlanError("Experiment locked. Reconcile pending or failed usage.")
        limits = self.db.execute("SELECT maximum,ceiling FROM limits_by_run WHERE experiment=?",
                                 (self.name,)).fetchone()
        count, cap = limits or (self.maximum, self.ceiling)
        if (len(rows)+len(costs) > min(count, self.maximum)
                or sum(r["cost"] for r in rows)+sum(costs) > min(cap, self.ceiling)):
            raise PlanError("Request or spending ceiling exceeded.")

    def _reservation(self, service, units, identity):
        cost = self.price(service, units)
        self.check([cost])
        return cost

    @contextmanager
    def attempt(self, service, units, identity, context):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cost = self._reservation(service, units, identity)
            self.db.execute("INSERT OR IGNORE INTO limits_by_run VALUES (?,?,?)",
                            (self.name, self.maximum, self.ceiling))
            try:
                self.db.execute("""INSERT INTO attempts(experiment,identity,service,units,cost,context)
                                   VALUES (?,?,?,?,?,?)""",
                                (self.name, identity, service, units, cost, json.dumps(context)))
            except sqlite3.IntegrityError:
                raise PlanError("Duplicate request blocked.") from None
        started = monotonic()
        event = {}
        outcome = "failed"
        try:
            if self.stop_file.exists():
                raise PlanError("Stopped")
            yield event
            outcome = "ok"
        except PlanError as exc:
            event["error"] = str(exc)
            raise
        finally:
            event["latency_ms"] = round((monotonic()-started)*1000, 2)
            with self.db:
                self.db.execute("UPDATE attempts SET outcome=?,details=? WHERE experiment=? AND identity=?",
                                (outcome, json.dumps(event), self.name, identity))
