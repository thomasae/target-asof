"""Load two more Open Targets tables into the store: evidence by data source, and disease parents.

Run in the project's own environment (it needs pyarrow), from the project root,
after scripts/download_extras.sh:

    .venv/bin/python scripts/ingest_extras.py --release 26.09

It adds two tables to target_asof.sqlite and leaves the existing ones alone
(see src/target_asof/extras.py). Then:

    .venv/bin/python scripts/feature_additions.py     # sections 5c and 5d now run

It first prints the column names of one file per dataset. If a loader then
fails, send that printout: the column names have not been seen first-hand.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from target_asof import extras
from target_asof.store import Store


def peek(folder: Path) -> None:
    files = sorted(p for p in folder.rglob("*") if p.suffix in {".parquet", ".json", ".jsonl"})
    if not files:
        raise SystemExit(f"No data files under {folder}. Run scripts/download_extras.sh first.")
    first = pd.read_parquet(files[0]) if files[0].suffix == ".parquet" else pd.read_json(files[0], lines=True)
    print(f"\n{folder}: {len(files)} files. First file: {len(first)} rows, columns:")
    print(first.dtypes.to_string())
    if "aggregationValue" in first.columns:
        print("aggregationValue in this file:", first["aggregationValue"].value_counts().to_dict())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", default="26.09")
    parser.add_argument("--data", default="data")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--only", choices=["by-source", "disease"], help="load only one of the two")
    args = parser.parse_args()
    root = Path(args.data) / args.release
    store = Store(args.db)
    try:
        if args.only in (None, "disease"):
            peek(root / "disease")
            n = extras.ingest_disease_parents(store, root / "disease", args.release)
            print(f"disease_parents: {n:,} rows")
        if args.only in (None, "by-source"):
            peek(root / "association_by_datasource_direct")
            summary = extras.ingest_by_source(store, root / "association_by_datasource_direct", args.release)
            print("reconstructed_source rows per source:", summary["loaded"])
            print("sources not loaded (rows in the files):", summary["skipped_sources"])
            missing = [s for s in extras.GENETIC_SOURCES if s not in summary["loaded"]]
            if missing:
                print("expected but not found (check the names above against extras.SOURCE_GROUPS):", missing)
    finally:
        store.close()


if __name__ == "__main__":
    main()
