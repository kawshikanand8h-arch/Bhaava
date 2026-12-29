"""Non-billable local readiness check. No network client or dispatch option."""
import argparse
from datetime import date
from importlib.metadata import PackageNotFoundError, version

from bhaava.core.config import Settings
from bhaava.providers.bulbul import UNAVAILABLE
from bhaava.providers.flash import BulbulFlash
from bhaava.services.credits import ASR, CHAT, CONTEXT, FLASH, RATE_EXPIRY, CreditBudget, Limits, estimate
from bhaava.services.validation import load_cases, plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("speech", "flash"), default="speech")
    parser.add_argument("--takes", type=int, choices=(1, 2), default=1)
    parser.add_argument("--directions", action="store_true")
    parser.add_argument("--transcribe", action="store_true")
    try:
        args = parser.parse_args(argv)
        settings = Settings.from_env()
    except (ValueError, TypeError):
        print("Invalid budget or timeout. No requests made.")
        return 2
    print("LOCAL PLAN ONLY · zero inference · no authorization to spend")
    print("SARVAM_API_KEY:", "present" if settings.api_key else "missing")
    try:
        sdk = version("sarvamai")
    except PackageNotFoundError:
        sdk = "missing"
    print("sarvamai:", sdk, "· tested version 0.1.54a1")
    if sdk != "0.1.54a1":
        print("SDK missing or unverified. Install requirements-sarvam.txt before SDK validation.")
    if date.today() > RATE_EXPIRY:
        print("Rate review overdue. Historical estimates only; paid reservations disabled.")
    print("Existing render call limit:", settings.call_budget, "· live validation credit allowance: ₹0")
    print(UNAVAILABLE)
    if args.model == "speech":
        print("Speech price N/A. Blocked. No Flash fallback.")
        return 0
    provider = BulbulFlash(None, CreditBudget(Limits()))
    requests = plan(load_cases()["EN01"], provider)[:args.takes]
    payloads = [provider.payload(r) for r in requests]
    total = sum(estimate(FLASH, len(p["text"])) for p in payloads)
    print("EN01 · Flash only · simran_en_customer · en-IN · 16000 Hz WAV")
    print("Pace:", [p["pace"] for p in payloads], "· characters:", sum(len(p["text"]) for p in payloads))
    print(f"TTS {len(requests)} · 105B {int(args.directions)} · Saaras {len(requests) if args.transcribe else 0}")
    if args.directions:
        total += estimate(CHAT, CONTEXT)
    if args.transcribe:
        total += len(requests)*estimate(ASR, 30)
    print(f"Conservative PAYG reservation ₹{total/1_000_000:.6f} before GST. Access and rights unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
