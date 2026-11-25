"""Per-trial features for CT Open questions, built the same way for every round.

Everything here is known before a trial reads out:

    support            genetic evidence for a drug target at trial start
                       (`ctopen.genetic_support`, from the store's as-of queries)
    phase              the trial's phase, from Open Targets `clinical_report`
    placebo_control    the trial has a placebo or sham arm (CT Open's own record)
    active_control     the trial has an active comparator arm (same)

Not used on purpose: trial status and stop reasons. They are in the store but
describe how the trial ended, which is the thing being forecast.

`trial_table` keeps a CSV cache per Open Targets release, so a new round only
needs the store for trials it has not seen before.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pandas as pd

from . import ctopen, regfeat
from .store import Store

PHASE_GROUPS = {
    "EARLY_PHASE_1": "1", "PHASE_1": "1", "PHASE_1_2": "1",
    "PHASE_2": "2",
    "PHASE_2_3": "3", "PHASE_3": "3",
    "PHASE_4": "4", "APPROVAL": "4",
}
TRIAL_COLUMNS = ctopen.SUPPORT_COLUMNS + ["phase"]


def phase_group(stage) -> str:
    """Open Targets' harmonised stage as '1', '2', '3', '4' or 'unknown'."""
    return PHASE_GROUPS.get(str(stage).upper(), "unknown")


def trial_phase(store: Store, nct_ids) -> pd.DataFrame:
    """One row per trial id with its phase group. Trials not in the store get 'unknown'."""
    ids = sorted(set(nct_ids))
    found: dict[str, str] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ",".join("?" * len(chunk))
        rows = store.con.execute(
            f"SELECT nct_id, clinical_stage, COUNT(*) FROM trial_links WHERE nct_id IN ({marks}) "
            "GROUP BY nct_id, clinical_stage ORDER BY COUNT(*)", chunk).fetchall()
        for nct_id, stage, _ in rows:  # ascending count, so the most common stage wins
            found[nct_id] = phase_group(stage)
    return pd.DataFrame({"nct_id": ids, "phase": [found.get(i, "unknown") for i in ids]})


def trial_table(nct_ids, db: str | Path | None = None, cache: str | Path | None = None) -> pd.DataFrame:
    """Support and phase per trial. Reads `cache`, asks the store only for what is missing.

    The cache may be an older support-only CSV; the phase column is added.
    """
    ids = sorted(set(nct_ids))
    cached = pd.DataFrame(columns=TRIAL_COLUMNS)
    if cache is not None and Path(cache).exists():
        cached = pd.read_csv(cache)
        cached["support"] = cached["support"].fillna("none linked")
        cached["support_today"] = cached["support_today"].fillna("none linked")
        if "phase" not in cached.columns:
            cached["phase"] = None
    new_ids = [i for i in ids if i not in set(cached["nct_id"])]
    no_phase = cached.loc[cached["phase"].isna(), "nct_id"].tolist()
    if new_ids or no_phase:
        if db is None or not Path(db).exists():
            raise FileNotFoundError(
                f"{len(new_ids)} trials are not in the cache and {len(no_phase)} lack a phase. "
                f"The store is needed for them, and {db!r} was not found.")
        store = Store(db)
        try:
            if new_ids:
                fresh = ctopen.genetic_support(store, new_ids)
                fresh["phase"] = None
                cached = fresh if cached.empty else pd.concat([cached, fresh], ignore_index=True)
            todo = cached.loc[cached["phase"].isna(), "nct_id"]
            phases = trial_phase(store, todo).set_index("nct_id")["phase"]
            fill = cached["nct_id"].map(phases)
            cached["phase"] = cached["phase"].where(cached["phase"].notna(), fill)
        finally:
            store.close()
        if cache is not None:
            Path(cache).parent.mkdir(parents=True, exist_ok=True)
            cached[TRIAL_COLUMNS].sort_values("nct_id").to_csv(cache, index=False)
    cached["phase"] = cached["phase"].astype(str)
    return cached[cached["nct_id"].isin(ids)][TRIAL_COLUMNS].reset_index(drop=True)


def _arms(item: dict) -> list[dict]:
    arms = item.get("arms")
    if isinstance(arms, str):
        try:
            arms = ast.literal_eval(arms)
        except (ValueError, SyntaxError):
            return []
    return [a for a in (arms or []) if isinstance(a, dict)]


def arm_features(benchmark: dict) -> pd.DataFrame:
    """Per trial: does it have a placebo or sham arm, an active comparator arm."""
    rows: dict[str, dict] = {}
    for (nct_id, _), item in benchmark.items():
        types = {str(a.get("type")).upper() for a in _arms(item)}
        row = rows.setdefault(nct_id, {"nct_id": nct_id, "placebo_control": False, "active_control": False})
        row["placebo_control"] |= bool(types & {"PLACEBO_COMPARATOR", "SHAM_COMPARATOR"})
        row["active_control"] |= "ACTIVE_COMPARATOR" in types
    return pd.DataFrame(list(rows.values()), columns=["nct_id", "placebo_control", "active_control"])


def build(benchmark: dict, db: str | Path | None = None, cache: str | Path | None = None) -> pd.DataFrame:
    """The questions table of a round with every feature column attached.

    Works for a round without answers (`answer_idx` is then empty), so the
    same call serves past benchmarks and a live entry.
    """
    q = ctopen.questions(benchmark)
    q = q.merge(trial_table(q["nct_id"], db, cache), on="nct_id", how="left")
    q = q.merge(arm_features(benchmark), on="nct_id", how="left")
    return q.reset_index(drop=True)


def build_live(live: dict, db: str | Path | None = None, cache: str | Path | None = None) -> pd.DataFrame:
    """Like `build`, for a live round's JSON question file (`ctopen.load_live`)."""
    q = ctopen.live_questions(live)
    q = q.merge(trial_table(q["nct_id"], db, cache), on="nct_id", how="left")
    q = q.merge(arm_features(ctopen.live_arms(live)), on="nct_id", how="left")
    return q.reset_index(drop=True)


def build_registry(benchmark: dict, trials: pd.DataFrame, db: str | Path | None = None,
                   cache: str | Path | None = None) -> pd.DataFrame:
    """`build`, plus the registry, question and genetics columns of `regfeat.attach`.

    `trials` is `regfeat.trial_table` of the registry records covering the round.
    """
    options = [opts for item in benchmark.values() for opts in item["question_list_of_lists"]]
    return regfeat.attach(build(benchmark, db, cache), trials, options)


def build_registry_live(live: dict, trials: pd.DataFrame, db: str | Path | None = None,
                        cache: str | Path | None = None) -> pd.DataFrame:
    """`build_registry` for a live round's JSON question file and its auxiliary records."""
    options = [item["question_options"] for item in live.values()]
    return regfeat.attach(build_live(live, db, cache), trials, options)
