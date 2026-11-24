"""Link clinical trials to target-disease pairs, and attach evidence as of trial start.

Open Targets (release 26.03 onward) publishes `clinical_report`: one record per
source document, which for ClinicalTrials.gov is one trial (one NCT id) with
the drugs and diseases it studied, already mapped to ChEMBL and EFO ids.
`drug_mechanism_of_action` maps drugs to their targets. Joining the two gives

    trial -> drug -> target
    trial -> disease

so each trial becomes a set of (target, disease) pairs with a start date.

The exact parquet column names have not been seen first-hand yet (see
docs/DATA_NOTES.md). The normalizers accept the plausible spellings and fail
loudly on anything else.
"""

from __future__ import annotations

import datetime as dt
import re

import pandas as pd

from .schema import SchemaError
from .store import Store

NCT = re.compile(r"NCT\d{8}", re.IGNORECASE)  # the real files use lowercase ids

REPORT_COLUMNS = [
    "report_id", "nct_id", "trial_start_date", "clinical_stage",
    "overall_status", "stop_reasons", "drug_id", "disease_id",
]
LINK_COLUMNS = REPORT_COLUMNS[:-1] + ["target_id", "disease_id"]


def _column(df: pd.DataFrame, names: list[str], required: bool = True):
    for name in names:
        if name in df.columns:
            return df[name]
    if required:
        raise SchemaError(
            f"None of the columns {names} found. Columns present: "
            + ", ".join(sorted(map(str, df.columns)))
        )
    return pd.Series([None] * len(df), index=df.index)


def _ids(items, id_keys: list[str], nested_key: str) -> list[str]:
    """Pull ids out of a list that may hold strings, {idKey: ..} or {nested: {id: ..}}."""
    if items is None or isinstance(items, float):
        return []
    found = []
    for item in items:
        if item is None:
            continue
        if isinstance(item, str):
            found.append(item)
            continue
        value = next((item[k] for k in id_keys if item.get(k)), None)
        if value is None and isinstance(item.get(nested_key), dict):
            value = item[nested_key].get("id")
        if value is None and isinstance(item.get(nested_key), str):
            value = item[nested_key]
        if value:
            found.append(value)
    return sorted(set(found))


def _nct(*values) -> str | None:
    for value in values:
        if isinstance(value, str):
            match = NCT.search(value)
            if match:
                return match.group(0).upper()
    return None


def normalize_reports(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (trial, drug, disease). Keeps only indication reports that carry an NCT id."""
    if "type" in df.columns:
        df = df[df["type"].isna() | (df["type"].astype(str).str.upper() == "INDICATION")]
    ids = _column(df, ["id"])
    urls = _column(df, ["url"], required=False)
    stops = _column(df, ["trialStopReasonCategories"], required=False)
    base = pd.DataFrame(
        {
            "report_id": ids.to_numpy(),
            "nct_id": [_nct(i, u) for i, u in zip(ids, urls)],
            "trial_start_date": _column(df, ["trialStartDate"], required=False).to_numpy(),
            "clinical_stage": _column(df, ["clinicalStage"], required=False).to_numpy(),
            "overall_status": _column(df, ["trialOverallStatus"], required=False).to_numpy(),
            "stop_reasons": [
                ";".join(map(str, s)) if s is not None and not isinstance(s, float) else None
                for s in stops
            ],
            "drug_id": [_ids(x, ["drugId"], "drug") for x in _column(df, ["drugs"])],
            "disease_id": [_ids(x, ["diseaseId"], "disease") for x in _column(df, ["diseases"])],
        }
    )
    base = base.dropna(subset=["nct_id"])
    long = base.explode("drug_id").explode("disease_id").dropna(subset=["drug_id", "disease_id"])
    long["trial_start_date"] = long["trial_start_date"].astype("string").str.slice(0, 10)
    return long[REPORT_COLUMNS].drop_duplicates().reset_index(drop=True)


def normalize_moa(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (drug, target) from the mechanism-of-action table."""
    drugs = _column(df, ["chemblIds", "drugIds", "drugId"])
    targets = _column(df, ["targets", "targetIds", "targetId"])

    def as_list(value):
        if value is None or isinstance(value, float):
            return []
        return [value] if isinstance(value, str) else _ids(value, ["id", "targetId", "drugId"], "x")

    pairs = pd.DataFrame(
        {"drug_id": [as_list(d) for d in drugs], "target_id": [as_list(t) for t in targets]}
    )
    long = pairs.explode("drug_id").explode("target_id").dropna()
    return long.drop_duplicates().reset_index(drop=True)


def link(reports: pd.DataFrame, moa: pd.DataFrame) -> pd.DataFrame:
    """Trials joined to targets through their drugs. Drugs without a known target drop out."""
    merged = reports.merge(moa, on="drug_id", how="inner")
    return merged[LINK_COLUMNS].drop_duplicates().reset_index(drop=True)


def features(
    store: Store, links: pd.DataFrame, datatype: str = "genetic_association"
) -> pd.DataFrame:
    """For each trial-target-disease row, the evidence at trial start and the evidence today.

    known_at_start   evidence of this datatype existed, on the reconstructed
                     record, in the last full year before the trial started
    hindsight_only   evidence exists today but did not at trial start. Using
                     today's score as a feature for this trial would be leakage.
    """
    rows = []
    cache: dict[tuple, tuple] = {}
    for record in links.to_dict("records"):
        start = _date(record.get("trial_start_date"))
        key = (record["target_id"], record["disease_id"], start)
        if key not in cache:
            current = _pick(store.reconstructed_latest(key[0], key[1]), datatype)
            asof = (
                _pick(store.reconstructed_as_of(key[0], key[1], start), datatype)
                if start
                else (None, None)
            )
            cache[key] = (asof, current)
        (asof_score, asof_year), (current_score, _) = cache[key]
        known = bool(asof_score and asof_score > 0) if start else None
        rows.append(
            {
                **record,
                "datatype": datatype,
                "asof_score": asof_score,
                "asof_year": asof_year,
                "current_score": current_score,
                "known_at_start": known,
                "hindsight_only": (
                    bool(current_score and current_score > 0 and not known) if start else None
                ),
            }
        )
    return pd.DataFrame(rows)


def _date(value) -> dt.date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def _pick(frame: pd.DataFrame, datatype: str) -> tuple:
    hit = frame[frame["datatype"] == datatype]
    if hit.empty:
        return (None, None)
    row = hit.iloc[0]
    return (float(row["score"]), int(row["year"]))
