"""One-request 105B/Saaras validation. Default execution is a local plan."""
import argparse
import json
import re
import sqlite3
import wave
from io import BytesIO
from contextlib import closing

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.expressive import Script
from bhaava.services.audio_storage import write_private
from bhaava.services.credits import ASR, CHAT, CONTEXT, estimate
from bhaava.services.ledger import Ledger
from bhaava.services.live import EXAMPLES, Study, transcript, VALIDATION_SCENE
from bhaava.services.recordings import Archive, enabled


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=("105b", "saaras"))
    parser.add_argument("--experiment")
    parser.add_argument("--language", choices=EXAMPLES, default="English")
    parser.add_argument("--emotion", choices=("happy", "angry"), default="happy")
    parser.add_argument("--ceiling-paise", type=int, default=0)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--authorize", action="store_true", help="Confirm this billable request and approved input handling")
    parser.add_argument("--permit-audio-transfer", action="store_true")
    args = parser.parse_args(argv)
    service = CHAT if args.service == "105b" else ASR
    units = CONTEXT if service == CHAT else 30
    if not args.execute:
        basis = "full input context and 2,048 output tokens" if service == CHAT else "30-second REST maximum"
        if service == ASR and enabled("PRIVATE_PLAYBACK") and (archive := Archive.configured()):
            try:
                clip = archive.get(args.language, args.emotion)
                with wave.open(BytesIO(clip.audio)) as audio:
                    frames, rate = audio.getnframes(), audio.getframerate()
                    if frames > rate*30:
                        raise InvalidAudio
                    units = (frames+rate-1)//rate
                    basis = f"{args.language} {args.emotion}, {frames/rate:.3f} s, reserving {units} s"
            except (OSError, InvalidAudio, ValueError):
                print("Dry run · selected archive clip unavailable or invalid · no request sent")
                return 1
        print(f"Dry run · at most one {args.service} request · estimated upper reservation "
              f"₹{estimate(service, units)/1e6:.6f} excluding GST · {basis} · no request sent")
        return 0
    if not (args.authorize and args.experiment and re.fullmatch(r"[a-z0-9-]{1,40}", args.experiment)
            and 1 <= args.ceiling_paise <= 200):
        parser.error("Execution requires explicit authorization, an experiment code and a 1–200 paise ceiling.")
    if service == ASR and not (args.permit_audio_transfer and enabled("PRIVATE_PLAYBACK")):
        parser.error("Saaras requires separate audio-transfer permission and a private archive launch.")
    code, text = EXAMPLES[args.language]
    try:
        clip = None
        if service == ASR:
            archive = Archive.configured()
            if not archive:
                raise PlanError("Private archive configuration required.")
            clip = archive.get(args.language, args.emotion)
            target = archive.root / f"{clip.entry.digest}.transcript.json"
            if target.exists() or target.is_symlink():
                raise PlanError("Transcript already exists; review it in the Research Dashboard.")
        name = f"manual-validation:{args.service}:{args.experiment}"
        ledger = Ledger(name, approved=True, maximum=1, ceiling=args.ceiling_paise*10000)
        with closing(ledger.db):
            if service == CHAT:
                target = ledger.stop_file.parent / f"directions-{code}.json"
                if target.exists() or target.is_symlink():
                    raise PlanError("Saved directions already exist. Reopen them in Director Studio.")
                reply = Study(ledger).suggest(text, VALIDATION_SCENE)
                write_private(target, reply.model_dump_json().encode())
                print("Received two schema-validated directions. Review their creative fit separately.")
            else:
                script = Script(original=text, language_code=code, emotion=args.emotion)
                result = transcript(ledger, clip.audio, script)
                write_private(target, json.dumps(result, ensure_ascii=False).encode())
                print("Received a transcript and saved a private discrepancy review. Listen before classifying.")
        return 0
    except PlanError as exc:
        print(f"Validation stopped: {exc}")
    except (OSError, InvalidAudio, sqlite3.Error, ValueError):
        print("Validation unavailable. Check private storage or recording integrity; reconcile any reservation.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
