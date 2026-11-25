"""Open Targets Platform releases: names, dates and where their files live.

Layout facts and how far each has been verified are in docs/DATA_NOTES.md.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re

HTTPS_BASE = "https://ftp.ebi.ac.uk/pub/databases/opentargets/platform"
RSYNC_BASE = "rsync.ebi.ac.uk::pub/databases/opentargets/platform"

# First release with snake_case dataset folders directly under output/.
SNAKE_LAYOUT_FROM = (25, 3)
# Oldest release this code will build paths for. Older ones are JSON dumps
# with a different layout that has not been checked yet.
OLDEST_SUPPORTED = (21, 2)

# Canonical dataset name -> folder name in the older "etl/parquet" layout.
DATASETS = {
    "association_by_datatype_direct": "associationByDatatypeDirect",
    "association_overall_direct": "associationByOverallDirect",
    "association_by_datasource_direct": "associationByDatasourceDirect",
    "disease": "diseases",
    # Present from 26.03 only, so there is no older folder name.
    "clinical_report": None,
    "drug_mechanism_of_action": None,
}


def parse_release(release: str) -> tuple[int, int]:
    """'23.12' -> (23, 12)."""
    match = re.fullmatch(r"(\d{2})\.(\d{2})", release.strip())
    if not match:
        raise ValueError(f"Release must look like '23.12', got {release!r}")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValueError(f"Release {release!r} has no valid month")
    return year, month


def available_date(release: str) -> dt.date:
    """The date from which a release can be assumed public.

    Releases are named after their month. We use the last day of that month,
    which errs on the late side: for leakage control it is safer to assume
    evidence became available later than it really did.
    """
    year, month = parse_release(release)
    full_year = 2000 + year
    return dt.date(full_year, month, calendar.monthrange(full_year, month)[1])


def layout(release: str) -> str:
    """'snake' for 25.03 and later, 'etl' for 21.02 to 24.09."""
    parsed = parse_release(release)
    if parsed < OLDEST_SUPPORTED:
        raise NotImplementedError(
            f"Release {release} predates {OLDEST_SUPPORTED[0]}.{OLDEST_SUPPORTED[1]:02d}. "
            "Its layout has not been checked. See docs/DATA_NOTES.md."
        )
    return "snake" if parsed >= SNAKE_LAYOUT_FROM else "etl"


def dataset_path(release: str, dataset: str) -> str:
    """Path of a dataset below the platform root, without a leading slash."""
    if dataset not in DATASETS:
        raise ValueError(f"Unknown dataset {dataset!r}. Known: {sorted(DATASETS)}")
    if layout(release) == "snake":
        return f"{release}/output/{dataset}"
    if DATASETS[dataset] is None:
        raise NotImplementedError(f"{dataset} is only mapped for releases from 25.03 onward")
    return f"{release}/output/etl/parquet/{DATASETS[dataset]}"


def dataset_url(release: str, dataset: str) -> str:
    return f"{HTTPS_BASE}/{dataset_path(release, dataset)}"


def rsync_command(release: str, dataset: str, dest: str = "data") -> str:
    """The rsync command from the Open Targets docs, pointed at a local folder."""
    target = f"{dest.rstrip('/')}/{release}/{dataset}"
    return (
        f"mkdir -p {target} && rsync -rpltvz --delete "
        f"{RSYNC_BASE}/{dataset_path(release, dataset)}/ {target}/"
    )
