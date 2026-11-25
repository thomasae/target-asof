"""Two things read from dates: a drug's earlier trials, and how fast a trial reported.

Drug history (`drug_history`). Had one of the trial's drugs already been in
a phase 4 trial (so it was on the market for something), or in a phase 3
trial, that started before this trial did? Read from the store's trial
links (Open Targets `clinical_report`). Only the phase and start date of the
other trials are used, never their status or stop reason, so the feature
is known when the trial starts. Trials without a drug-to-target link are
not in the store and get zeros.

Reporting delay (`registry_dates`). Months from primary completion to the
first submission of results to ClinicalTrials.gov. This describes how a
trial ended and reported, so it must never be a feature. It is used only
to select training trials the way a live round selects its trials.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from .store import Store

MARKETED = {"PHASE_4", "APPROVAL"}
LATE = {"PHASE_3", "PHASE_2_3"}
HISTORY = ["h_drug_marketed", "h_drug_marketed_same_disease", "h_drug_phase3_before"]


def parse_date(value) -> dt.date | None:
    """A registry date: YYYY-MM-DD, or YYYY-MM (taken as the first of the month)."""
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 7:
            return dt.date.fromisoformat(value + "-01")
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def registry_dates(records: dict[str, dict]) -> pd.DataFrame:
    """Per trial: start, primary completion, first submission of results, and the delay in months."""
    rows = []
    for nct_id, record in records.items():
        status = (record.get("protocolSection", {}) or {}).get("statusModule", {}) or {}
        start = parse_date((status.get("startDateStruct") or {}).get("date"))
        done = parse_date((status.get("primaryCompletionDateStruct") or {}).get("date"))
        results = parse_date(status.get("resultsFirstSubmitDate"))
        delay = (results - done).days / 30.44 if done and results else None
        rows.append({"nct_id": nct_id, "start": start, "primary_completion": done,
                     "results_submitted": results, "reporting_delay_months": delay})
    return pd.DataFrame(rows, columns=["nct_id", "start", "primary_completion", "results_submitted",
                                       "reporting_delay_months"])


def drug_history(store: Store, starts: dict[str, dt.date | None]) -> pd.DataFrame:
    """One row per trial in `starts` (trial id to start date) with the HISTORY columns.

    A trial without a start date in `starts` falls back to the store's start
    date; without either, it gets zeros.
    """
    ids = sorted(starts)
    con = store.con
    con.execute("CREATE TEMP TABLE IF NOT EXISTS wanted_trials (nct_id TEXT PRIMARY KEY)")
    con.execute("DELETE FROM wanted_trials")
    con.executemany("INSERT INTO wanted_trials VALUES (?)", [(i,) for i in ids])
    own = pd.DataFrame(con.execute(
        "SELECT DISTINCT nct_id, drug_id, disease_id, trial_start_date FROM trial_links "
        "WHERE nct_id IN (SELECT nct_id FROM wanted_trials)").fetchall(),
        columns=["nct_id", "drug_id", "disease_id", "store_start"])
    others = pd.DataFrame(con.execute(
        "SELECT DISTINCT nct_id, drug_id, disease_id, clinical_stage, trial_start_date FROM trial_links "
        "WHERE trial_start_date IS NOT NULL AND clinical_stage IN ('PHASE_4', 'APPROVAL', 'PHASE_3', 'PHASE_2_3') "
        "AND drug_id IN (SELECT DISTINCT drug_id FROM trial_links WHERE nct_id IN (SELECT nct_id FROM wanted_trials))"
    ).fetchall(), columns=["other", "drug_id", "other_disease", "stage", "other_start"])
    out = pd.DataFrame({"nct_id": ids}).assign(**{c: 0.0 for c in HISTORY})
    if own.empty or others.empty:
        return out
    own["start"] = [starts.get(n) or parse_date(s) for n, s in zip(own["nct_id"], own["store_start"])]
    own = own.dropna(subset=["start"])
    others["other_start"] = others["other_start"].map(parse_date)
    pairs = own.merge(others.dropna(subset=["other_start"]), on="drug_id")
    pairs = pairs[(pairs["other"] != pairs["nct_id"]) & (pairs["other_start"] < pairs["start"])]
    marketed = pairs[pairs["stage"].isin(MARKETED)]
    flags = {
        "h_drug_marketed": set(marketed["nct_id"]),
        "h_drug_marketed_same_disease": set(marketed.loc[marketed["disease_id"] == marketed["other_disease"], "nct_id"]),
        "h_drug_phase3_before": set(pairs.loc[pairs["stage"].isin(LATE), "nct_id"]),
    }
    for column, hits in flags.items():
        out[column] = out["nct_id"].isin(hits).astype(float)
    return out
