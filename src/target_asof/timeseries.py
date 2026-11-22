"""Unpack the yearly timeseries that Open Targets embeds in its association tables.

From release 26.03 each association row carries a list of yearly entries:
{year, associationScore, novelty, yearlyEvidenceCount}. Open Targets builds it
from today's evidence and the date attached to each piece of evidence. We call
this the *reconstructed* history, as opposed to the *archived* history that
comes from the releases as they were actually published.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from .schema import SchemaError, detect

COLUMNS = [
    "target_id",
    "disease_id",
    "datatype",
    "year",
    "score",
    "novelty",
    "yearly_evidence_count",
]


def explode(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (target, disease, datatype, year)."""
    if detect(df) != "unified" or "timeseries" not in df.columns:
        raise SchemaError("This table has no embedded timeseries (needs release 26.03 or later).")

    base = pd.DataFrame(
        {
            "target_id": df["targetId"].to_numpy(),
            "disease_id": df["diseaseId"].to_numpy(),
            "datatype": df["aggregationValue"].to_numpy(),
            "entry": [_as_list(x) for x in df["timeseries"]],
        }
    )
    long = base.explode("entry", ignore_index=True).dropna(subset=["entry"])
    if long.empty:
        return pd.DataFrame(columns=COLUMNS)

    entries = pd.DataFrame(list(long["entry"]), index=long.index)
    out = pd.DataFrame(
        {
            "target_id": long["target_id"],
            "disease_id": long["disease_id"],
            "datatype": long["datatype"],
            "year": entries.get("year"),
            "score": entries.get("associationScore"),
            "novelty": entries.get("novelty"),
            "yearly_evidence_count": entries.get("yearlyEvidenceCount"),
        }
    )
    out = out.dropna(subset=["year"])
    out["year"] = out["year"].astype(int)
    return out[COLUMNS].reset_index(drop=True)


def _as_list(value) -> list:
    """Parquet gives numpy arrays of dicts, JSON gives lists, missing gives None/NaN."""
    if value is None:
        return []
    if isinstance(value, float):  # NaN
        return []
    return [dict(item) for item in value if item is not None]


def safe_year(as_of: dt.date) -> int:
    """Latest timeseries year that is fully in the past on `as_of`.

    An entry for year Y includes evidence dated anywhere in Y. To be sure
    nothing dated after `as_of` slips in, only use entries up to the previous
    year, unless `as_of` is 31 December.
    """
    if (as_of.month, as_of.day) == (12, 31):
        return as_of.year
    return as_of.year - 1
