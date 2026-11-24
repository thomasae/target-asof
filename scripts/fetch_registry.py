"""Download ClinicalTrials.gov records for every trial in CT Open's older files.

Run on your own machine (it needs the internet), from the project root:

    .venv/bin/python scripts/fetch_registry.py

It reads the trial ids from the training set, Winter 2025, Summer 2025 and
Summer 2026, and writes one record per line to
../CT_Open/live/registry_records.jsonl (about 8,000 trials, 10 to 15 minutes,
a few hundred MB). It can be stopped and rerun; it continues where it left off.
Winter 2027 is not fetched: its auxiliary file already holds these records.

Read the leakage warning in src/target_asof/registry.py before using the
records as features.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from target_asof import ctopen, registry

DEFAULT_FILES = [
    "../CT_Open/datasets/Train_2025_part1.pickle", "../CT_Open/datasets/Train_2025_part2.pickle",
    "../CT_Open/datasets/Train_2025_part3.pickle", "../CT_Open/datasets/Winter_2025.pickle",
    "../CT_Open/datasets/Summer_2025.pickle", "../CT_Open/live/summer_2026_with_answers.pickle",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--files", nargs="*", default=DEFAULT_FILES, help="CT Open pickle files to take trial ids from")
    parser.add_argument("--out", default="../CT_Open/live/registry_records.jsonl")
    parser.add_argument("--batch", type=int, default=100)
    parser.add_argument("--limit", type=int, help="fetch only the first N trials (for a quick test)")
    args = parser.parse_args()

    ids = set()
    for path in args.files:
        if not Path(path).exists():
            print(f"skipping {path}: not found")
            continue
        ids |= {key[0].upper() for key in ctopen.load(path)}
    ids = sorted(ids)[: args.limit] if args.limit else sorted(ids)
    summary = registry.fetch_all(ids, args.out, batch=args.batch)
    print(summary)
    print(f"saved to {args.out}")


if __name__ == "__main__":
    main()
