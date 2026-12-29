"""Plan without writing, or explicitly run a local tone simulation."""
import argparse
import asyncio
import sys

from bhaava.core.config import ROOT
from bhaava.providers.bulbul import UNAVAILABLE
from bhaava.providers.fixture import Fixture
from bhaava.services.experiments import ExperimentConfiguration, ExperimentStore, new_run


def preview(store, doc):
    store._check()
    c = doc.run.config
    print(UNAVAILABLE)
    print(f"Synthetic fixture only · seed {c.seed} · baseline budget {c.budget} · investigation reserve {c.investigation_budget}")
    missing = 0
    for item in doc.run.cases:
        hits = sum(store.cache.lookup(Fixture.capabilities, r) is not None for r in item.requests)
        print(f"{item.case.id} {item.case.bucket}: simulation eligible; cached {hits}, missing {2-hits}")
        missing += 2-hits
    print(f"Expected fresh fixture requests: {min(missing, c.budget)}. Live synthesis / 105B / Saaras: 0 / 0 / 0.")
    print("No speech or listener evidence. Dry run writes nothing.")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--simulate", action="store_true")
    p.add_argument("--resume", metavar="UUID")
    p.add_argument("--seed", type=int)
    p.add_argument("--budget", type=int)
    p.add_argument("--investigation-budget", type=int)
    p.add_argument("--extended", action="store_true")
    p.add_argument("--investigate", nargs=3, metavar=("CASE", "TAKE", "HZ"))
    p.add_argument("--retry-failures", action="store_true")
    p.add_argument("--reports", action="store_true")
    args = p.parse_args(argv)
    if args.dry_run and (args.resume or args.reports or args.investigate or args.retry_failures):
        p.error("Dry run is read-only; use --simulate for run actions.")
    if args.resume and (args.extended or any(v is not None for v in (args.seed, args.budget, args.investigation_budget))):
        p.error("Resumed configuration is frozen.")
    if (args.investigate or args.retry_failures) and not args.resume:
        p.error("Investigations and retries require --resume.")
    store = ExperimentStore(ROOT / "data")
    try:
        config = ExperimentConfiguration(**{k: v for k, v in vars(args).items()
                                             if k in ExperimentConfiguration.model_fields and v is not None})
        doc = store.load(args.resume) if args.resume else new_run(config)
        if args.dry_run:
            preview(store, doc)
            return 0
        print("Synthetic fixture only · run", doc.run.experiment_id)
        doc = asyncio.run(store.execute(doc, retry_failures=args.retry_failures, investigation=args.investigate))
        print("Baseline:", doc.summary(), "\nInvestigation:", doc.summary(True))
        if args.reports:
            from bhaava.services.reports import write_reports
            print("Reports:", write_reports(store, doc))
        return 0
    except (ValueError, OSError):
        print("Check simulation arguments, frozen configuration and private files.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
