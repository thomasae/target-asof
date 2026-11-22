"""Load downloaded Open Targets folders into the store."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd

from . import schema, timeseries, trials
from .io import iter_tables
from .store import Store


def _keep(df, column: str, datatypes: Sequence[str] | None):
    if not datatypes:
        return df
    return df[df[column].isin(list(datatypes))]


def ingest_timeseries(
    store: Store, path: str | Path, release: str, datatypes: Sequence[str] | None = None
) -> int:
    """Load the reconstructed yearly history from a 26.03+ by-datatype association folder."""
    store.clear_reconstructed(release)
    total = 0
    for table in iter_tables(path):
        if schema.detect(table) != "unified":
            raise schema.SchemaError(
                f"Release {release} at {path} has no embedded timeseries. "
                "Use a release from 26.03 onward, or ingest it with ingest-release."
            )
        table = _keep(table, "aggregationValue", datatypes)
        total += store.add_reconstructed(timeseries.explode(table), release)
    return total


def ingest_release(
    store: Store, path: str | Path, release: str, datatypes: Sequence[str] | None = None
) -> int:
    """Load the scores of one archived release as they were published."""
    store.clear_archived(release)
    total = 0
    for table in iter_tables(path):
        canonical = _keep(schema.normalize(table), "datatype", datatypes)
        total += store.add_archived(canonical, release)
    return total


def ingest_trials(
    store: Store, reports_path: str | Path, moa_path: str | Path, release: str
) -> int:
    """Load clinical reports and mechanisms of action, and store trial-target-disease links."""
    moa = pd.concat([trials.normalize_moa(t) for t in iter_tables(moa_path)]).drop_duplicates()
    reports = pd.concat([trials.normalize_reports(t) for t in iter_tables(reports_path)])
    return store.replace_trial_links(trials.link(reports.drop_duplicates(), moa), release)
