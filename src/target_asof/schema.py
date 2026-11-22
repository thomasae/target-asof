"""Bring association tables from different Open Targets releases into one shape.

Canonical columns: target_id, disease_id, datatype, score, evidence_count.
"""

from __future__ import annotations

import pandas as pd

CANONICAL = ["target_id", "disease_id", "datatype", "score", "evidence_count"]


class SchemaError(ValueError):
    """The table does not look like any association schema we know."""


def detect(df: pd.DataFrame) -> str:
    cols = set(df.columns)
    if {"targetId", "diseaseId", "aggregationValue", "associationScore"} <= cols:
        return "unified"  # 26.03 and later, with an embedded timeseries
    if {"targetId", "diseaseId", "datatypeId", "score"} <= cols:
        return "legacy"  # older by-datatype tables
    raise SchemaError(
        "Unrecognised association schema. Columns found: "
        + ", ".join(sorted(map(str, df.columns)))
        + ". Add a mapping in target_asof/schema.py and note it in docs/DATA_NOTES.md."
    )


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Return the canonical columns. Extra columns (such as timeseries) are dropped."""
    kind = detect(df)
    if kind == "unified":
        if "aggregationType" in df.columns:
            types = set(df["aggregationType"].dropna().unique())
            if types - {"datatypeId"}:
                raise SchemaError(
                    f"Expected a by-datatype table, found aggregationType values {sorted(types)}"
                )
        out = pd.DataFrame(
            {
                "target_id": df["targetId"],
                "disease_id": df["diseaseId"],
                "datatype": df["aggregationValue"],
                "score": df["associationScore"],
                "evidence_count": df.get("evidenceCount"),
            }
        )
    else:
        out = pd.DataFrame(
            {
                "target_id": df["targetId"],
                "disease_id": df["diseaseId"],
                "datatype": df["datatypeId"],
                "score": df["score"],
                "evidence_count": df.get("evidenceCount"),
            }
        )
    return out[CANONICAL].reset_index(drop=True)
