"""Single-experiment pay-as-you-go reservations, in integer millionths of INR."""
import os
from datetime import date
from threading import Lock

from pydantic import Field

from bhaava.core.exceptions import PlanError
from bhaava.core.schemas import Record

FLASH = "bulbul:v4-flash"
CHAT = "sarvam-105b"
ASR = "saaras:v4"
MAX_OUTPUT = 2048
CONTEXT = 128_000
RATE_EXPIRY = date(2026, 12, 31)


class Limits(Record):
    # A first validation is at most one pair, one suggestion and two checks.
    tts: int = Field(default=0, strict=True, ge=0, le=2)
    chat: int = Field(default=0, strict=True, ge=0, le=1)
    asr: int = Field(default=0, strict=True, ge=0, le=2)
    max_paise: int = Field(default=0, strict=True, ge=0, le=200)


class ReservationDenied(PlanError):
    """No request was dispatched."""


def estimate(model, units):
    """Flash characters, rounded-up ASR seconds, or chat input tokens plus capped output."""
    if type(units) is not int or units < 1:
        raise PlanError("Invalid billable quantity.")
    if model == FLASH and units <= 2500:
        return units * 2000
    if model == ASR and units <= 30:
        return (units * 490_000 + 59) // 60
    if model == CHAT and units <= CONTEXT:
        return units * 10 + MAX_OUTPUT * 25
    raise PlanError("Unpriced model or unsupported input length.")


class CreditBudget:
    """Share one instance across all services. Reserve before dispatch; never refund failures."""

    def __init__(self, limits: Limits, *, approved=False):
        self._limits = Limits.model_validate(limits.model_dump(), strict=True)
        self._approved = approved is True
        self._lock = Lock()
        self._counts = {FLASH: 0, CHAT: 0, ASR: 0}
        self._reserved = 0
        self._stopped = False

    @property
    def reserved_micro_inr(self):
        return self._reserved

    @property
    def counts(self):
        return self._counts.copy()

    def stop(self):
        with self._lock:
            self._stopped = True

    def reserve(self, model, units):
        if model == CHAT and units != CONTEXT:
            raise PlanError("Reserve the full chat context before dispatch.")
        cost = estimate(model, units)
        with self._lock:
            if not self._approved or self._stopped or date.today() > RATE_EXPIRY:
                raise ReservationDenied("Validation not approved, stopped, or price review required.")
            limit = {FLASH: self._limits.tts, CHAT: self._limits.chat, ASR: self._limits.asr}[model]
            if self._counts[model] >= limit or self._reserved + cost > self._limits.max_paise * 10_000:
                raise ReservationDenied("Validation request or credit budget exhausted.")
            self._reserved += cost
            self._counts[model] += 1


def reserve_sdk(client, budget, model, units):
    """Keep the existing keyless-environment test doubles isolated from real SDK traffic."""
    if budget is not None:
        if not isinstance(budget, CreditBudget):
            raise ReservationDenied("Invalid validation budget.")
        budget.reserve(model, units)
        return
    if type(client).__module__ != "unittest.mock" or os.getenv("SARVAM_API_KEY", "").strip():
        raise ReservationDenied("A shared credit budget is required for Sarvam.")
