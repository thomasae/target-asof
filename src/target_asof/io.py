"""Read Open Targets tables from disk, one file at a time to keep memory bounded."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pandas as pd

PARQUET = {".parquet"}
JSONL = {".json", ".jsonl"}


def iter_tables(path: str | Path) -> Iterator[pd.DataFrame]:
    """Yield one DataFrame per data file under `path` (a file or a folder).

    Open Targets ships each dataset as a folder of part files. Parquet is the
    normal case and needs pyarrow. JSON lines is supported for older releases
    and for small test fixtures.
    """
    root = Path(path)
    if not root.exists():
        raise FileNotFoundError(f"{root} does not exist")
    files = [root] if root.is_file() else sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix in PARQUET | JSONL
    )
    if not files:
        raise FileNotFoundError(f"No .parquet or .json/.jsonl files under {root}")
    for file in files:
        if file.suffix in PARQUET:
            yield pd.read_parquet(file)
        else:
            yield pd.read_json(file, lines=True)
