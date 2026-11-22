"""Hindsight audit: does the reconstructed history agree with what was actually published?

For one archived release we take the reconstructed scores as of the same
moment and compare the two, datatype by datatype.

Reading the result:
  only_archived       pairs the release listed that the reconstruction lacks for
                      that year. Evidence that was later withdrawn, re-dated,
                      or re-mapped to another target or disease.
  only_reconstructed  pairs the reconstruction places in the past that the
                      release did not list. This is the hindsight signal:
                      knowledge attributed to a time when the platform did not
                      have it.
  rank_correlation    agreement in ordering among shared pairs. Scoring methods
                      changed between releases, so compare ranks, not values.
"""

from __future__ import annotations

import pandas as pd

from . import releases
from .store import Store
from .timeseries import safe_year

KEYS = ["target_id", "disease_id", "datatype"]


def compare(store: Store, release: str) -> pd.DataFrame:
    archived = store.archived_snapshot(release)
    if archived.empty:
        raise ValueError(f"Release {release} has not been ingested into the store")
    year = safe_year(releases.available_date(release))
    reconstructed = store.reconstructed_snapshot(year)

    archived = archived[archived["score"] > 0]
    reconstructed = reconstructed[reconstructed["score"] > 0]
    merged = archived.merge(
        reconstructed, on=KEYS, how="outer", suffixes=("_archived", "_reconstructed"), indicator=True
    )

    rows = []
    for datatype, group in merged.groupby("datatype"):
        both = group[group["_merge"] == "both"]
        n_archived = int((group["_merge"] != "right_only").sum())
        n_reconstructed = int((group["_merge"] != "left_only").sum())
        rows.append(
            {
                "datatype": datatype,
                "release": release,
                "reconstructed_year": year,
                "n_archived": n_archived,
                "n_reconstructed": n_reconstructed,
                "n_both": len(both),
                "only_archived": int((group["_merge"] == "left_only").sum()),
                "only_reconstructed": int((group["_merge"] == "right_only").sum()),
                "share_reconstructed_unseen": _share(
                    int((group["_merge"] == "right_only").sum()), n_reconstructed
                ),
                "rank_correlation": _rank_correlation(both),
            }
        )
    return pd.DataFrame(rows)


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _rank_correlation(both: pd.DataFrame) -> float | None:
    """Spearman correlation, computed as Pearson on ranks (no scipy needed)."""
    if len(both) < 3:
        return None
    a = both["score_archived"].rank()
    b = both["score_reconstructed"].rank()
    if a.nunique() < 2 or b.nunique() < 2:
        return None
    return round(float(a.corr(b)), 4)
