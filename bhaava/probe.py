"""One fixed REST probe. No SDK, extra services, retries or recording retention."""
import argparse
import sqlite3
from io import BytesIO
import wave

from bhaava.core.exceptions import PlanError
from bhaava.providers.expressive import Script, Expressive, LABEL
from bhaava.services.ledger import Ledger, tariff, fingerprint

PROBE = Script(original="You came back!", emotion="happy", speaker="aparna_en_companion",
               language_code="en-IN")
EXPERIMENT = "access-probe"


class _UnknownCostProbe(Ledger):
    """CLI only. Shares the priced probe's durable, single-use reservation."""

    def __init__(self, *, authorized, acknowledged):
        super().__init__(EXPERIMENT, approved=authorized is True and acknowledged is True, maximum=1)

    def _reservation(self, service, units, identity):
        # Called under BEGIN IMMEDIATE, before any HTTP attempt.
        if (not self.approved or self.stop_file.exists() or self.name != EXPERIMENT
                or service != "tts" or units != 21 or identity != fingerprint(PROBE.payload())):
            raise PlanError("Only the authorized fixed access check is permitted.")
        if self.history():
            raise PlanError("Access check already reserved. Check dashboard usage.")
        if tariff() is not None:
            raise PlanError("Verified rate available. Use the priced probe.")
        return None  # Unknown, never a zero-cost estimate.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--authorize-one", action="store_true", help="Authorize one fixed TTS attempt.")
    parser.add_argument("--acknowledge-unknown-cost", action="store_true",
                        help="Accept unknown charges without a monetary ceiling. Requires --authorize-one.")
    args = parser.parse_args(argv)
    script = PROBE
    if script.text != "<happy>You came back!" or len(script.text) > 21:
        print("Unexpected access script. Blocked.")
        return 2
    print(LABEL, "· REST · en-IN ·", script.speaker, "· WAV · 90 s · retries 0")
    print(script.text, "·", len(script.text), "characters · maximum 1 attempt")
    rate = tariff()
    if rate:
        cost = max(rate.minimum_micro_inr, len(script.text)*rate.micro_inr_per_character)
        print(f"Reservation ₹{cost/1e6:.6f} · ceiling ₹{rate.probe_ceiling_micro_inr/1e6:.6f}")
    else:
        print("Cost unknown. A one-request limit cannot guarantee a monetary spending ceiling.", flush=True)
    if not args.authorize_one:
        print("Dry run · zero requests")
        return 2 if args.acknowledge_unknown_cost else 0
    if not rate and not args.acknowledge_unknown_cost:
        print("Blocked: verified pricing or explicit unknown-cost acknowledgement required.")
        return 2
    if rate and args.acknowledge_unknown_cost:
        print("Verified rate available. Use --authorize-one alone to enforce the priced ceiling.")
        return 2
    try:
        if rate:
            ledger = Ledger(EXPERIMENT, approved=True, maximum=1, ceiling=rate.probe_ceiling_micro_inr)
        else:
            ledger = _UnknownCostProbe(authorized=args.authorize_one, acknowledged=args.acknowledge_unknown_cost)
        context = dict(case="access", unknown_cost_acknowledged=args.acknowledge_unknown_cost,
                       language=script.language_code, speaker=script.speaker, codec="wav",
                       sample_rate=script.settings.speech_sample_rate, retries=0, timeout_seconds=90)
        result = Expressive().render(script, ledger, fingerprint(script.payload()), context)
        with wave.open(BytesIO(result.audio)) as wav:
            print("Valid WAV", wav.getframerate(), "Hz", wav.getnframes()/wav.getframerate(), "s")
        print("Request ID:", result.request_id, "Warnings:", result.warnings)
        print("AI-generated speech discarded. Check dashboard usage.")
        return 0
    except PlanError as exc:
        print(str(exc))
    except (OSError, sqlite3.Error):
        print("Private ledger unavailable. Check usage.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
