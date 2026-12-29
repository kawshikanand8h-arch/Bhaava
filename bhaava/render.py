"""Render one controlled pair. No implicit network mode."""
import argparse
import asyncio
import shutil
import subprocess
import sys

from bhaava.core.config import ROOT, Settings
from bhaava.core.exceptions import PlanError
from bhaava.providers.bulbul import DisabledSpeech
from bhaava.providers.fixture import Fixture
from bhaava.services.generation import generate
from bhaava.services.validation import load_cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--fixture", action="store_true", help="Offline test tones only")
    mode.add_argument("--live", action="store_true", help="Explicit speech opt-in")
    parser.add_argument("--budget", type=int, choices=(0, 1, 2))
    parser.add_argument("--memory-only", action="store_true")
    parser.add_argument("--play", action="store_true", help="Pipe WAV to aplay or ffplay")
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env(args.budget)
        case = load_cases()[args.case]
        provider = Fixture() if args.fixture else DisabledSpeech()
        caps = provider.capabilities
        print(f"{case.id} | {case.bucket} | {caps.provider}")
        if args.dry_run:
            print("Dry run: 0 calls. Same text, speaker, model, language and format.")
            print("Intended contrast:", " / ".join(s.intention for s in case.scenes))
            print(caps.unavailable_reason or "Provider configured.")
            return 0
        if args.play and not caps.allow_playback:
            raise PlanError("Playback permission not verified.")
        storage = None if args.memory_only or not caps.allow_storage else ROOT / "data"
        result = asyncio.run(generate(case, provider, settings, live=args.live, storage=storage))
    except PlanError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (ValueError, KeyError, TypeError, OSError):
        print("Check case ID, case bank and environment settings.", file=sys.stderr)
        return 2

    print(f"Live attempts: {result.live_attempts}")
    failed = False
    for take in (result.pair.a, result.pair.b):
        meta = take.metadata
        detail = meta.error or "memory only"
        if meta.take in result.storage_errors:
            detail = f"{detail}; private write failed"
            failed = True
        elif storage and take.audio:
            detail = f"data/audio/{meta.audio_ref}.wav"
        print(f"{meta.take}: {meta.status} | {meta.source} | {detail}")
        failed |= not bool(take.audio)
        if args.play and take.audio:
            try:
                command = ["aplay", "-q"] if shutil.which("aplay") else [
                    "ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-i", "pipe:0"
                ]
                subprocess.run(command, input=take.audio, check=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                print("Check aplay or ffplay and the audio device.", file=sys.stderr)
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
