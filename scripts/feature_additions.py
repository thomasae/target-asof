"""Features and training choices tried after the first Winter 2027 entry, one at a time.

    python scripts/feature_additions.py

Each addition is compared with the entry model (`target_asof.entry`) on
held-out training trials and on Winter 2025. Summer 2026 is not read here.
An addition is only taken into the entry if it helps on both.

5a  Drug history: had a drug of the trial been in an earlier phase 4 or phase 3 trial.
5b  Training selected like a live round: only trials that reported soon after completion.
5c  Genetic support split by evidence source (needs scripts/ingest_extras.py to have run).
5d  Genetic support through parent and child disease terms (same).
Direction of effect is not here yet: it needs the Open Targets `evidence` dataset.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

import entry_checks as ec
from target_asof import entry, extras, history, model, registry
from target_asof.store import Store


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ctopen", default="../CT_Open")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    args = parser.parse_args()
    pd.set_option("display.width", 250)
    t = ec.load_tables(args.ctopen, args.db, args.cache)
    dates = history.registry_dates(registry.load(args.ctopen + "/live/registry_records.jsonl"))
    store = Store(args.db)
    try:
        hist = history.drug_history(store, dict(zip(dates["nct_id"], dates["start"])))
        ids = dates["nct_id"].tolist()
        by_source = extras.source_support(store, ids) if extras.has_table(store, "reconstructed_source") else None
        related = extras.related_support(store, ids) if extras.has_table(store, "disease_parents") else None
    finally:
        store.close()
    extra = dates[["nct_id", "reporting_delay_months"]].merge(hist, on="nct_id", how="outer")
    added = list(history.HISTORY)
    for block, columns in ((by_source, extras.BY_SOURCE), (related, extras.RELATED)):
        if block is not None:
            extra = extra.merge(block, on="nct_id", how="outer")
            added += columns
    train, winter, summer25 = (t[k].merge(extra, on="nct_id", how="left") for k in ("train", "winter25", "summer25"))
    for q in (train, winter, summer25):
        q[added] = q[added].fillna(0.0)
    early, late = model.time_split(train, 0.2)
    F = entry.FEATURES

    print("== 5a. Drug history. Share of trials with each flag")
    print(pd.DataFrame({name: q.drop_duplicates("nct_id")[history.HISTORY + ["g_not_linked"]].mean()
                        for name, q in (("training", train), ("Winter 2025", winter), ("Summer 2025", summer25))}).round(3))
    print("\nShare of answers a) by flag, training superiority questions (linked trials only)")
    sup = train[(train["category"] == "Superiority") & (train["g_not_linked"] == 0)]
    for col in history.HISTORY:
        g = sup.groupby(col)["answer_idx"].agg(share_a=lambda s: (s.astype(int) == 0).mean(), questions="size")
        print(col, g.round(3).to_dict("index"))
    variants = lambda fit_q: {"entry model": (fit_q, F, None),
                              "+ drug marketed (2 flags)": (fit_q, F + history.HISTORY[:2], None),
                              "+ drug marketed + phase 3 before": (fit_q, F + history.HISTORY, None)}
    ec.compare("Fit early training, score held-out training", late, variants(early), early, "entry model")
    ec.compare("Fit all training, score Winter 2025 (thresholds from Summer 2025)", winter, variants(train),
               summer25, "entry model")

    print("\n== 5b. Training selected like a live round")
    delay = train.drop_duplicates("nct_id")["reporting_delay_months"]
    print(f"Training trials with both dates: {delay.notna().sum()} of {len(delay)}. "
          f"Months from primary completion to results submitted: quartiles "
          f"{delay.quantile([0.25, 0.5, 0.75]).round(1).tolist()}")
    rows = []
    subsets = {"all training": train}
    for months in (12, 18, 24):
        subsets[f"results within {months} months"] = train[train["reporting_delay_months"].between(0, months)]
    subsets["results after 24 months"] = train[train["reporting_delay_months"] > 24]
    for name, q in subsets.items():
        rows.append({"training trials": name, "trials": q["nct_id"].nunique(), "questions": len(q),
                     **{f"share a) {ec.SHORT[c]}": v for c, v in entry.shares(q).items()}})
    rows.append({"training trials": "(Winter 2025)", "trials": winter["nct_id"].nunique(), "questions": len(winter),
                 **{f"share a) {ec.SHORT[c]}": v for c, v in entry.shares(winter).items()}})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    del subsets["results after 24 months"]
    ec.compare("Fit on the selected training trials, score Winter 2025 (thresholds from Summer 2025)", winter,
               {name: (q.reset_index(drop=True), F, None) for name, q in subsets.items()}, summer25, "all training")

    def addition(title, block, columns, variants_for):
        print(f"\n== {title}")
        if block is None:
            print("Not run: the store has no table for this yet. Run scripts/download_extras.sh, "
                  "then scripts/ingest_extras.py, then this script again.")
            return
        print(pd.DataFrame({name: q.drop_duplicates("nct_id")[columns + ["g_support"]].mean()
                            for name, q in (("training", train), ("Winter 2025", winter), ("Summer 2025", summer25))}).round(3))
        sup = train[(train["category"] == "Superiority") & (train["g_not_linked"] == 0)]
        for col in columns:
            g = sup.groupby(col)["answer_idx"].agg(share_a=lambda s: (s.astype(int) == 0).mean(), questions="size")
            print(col, g.round(3).to_dict("index"))
        ec.compare("Fit early training, score held-out training", late, variants_for(early), early, "entry model")
        ec.compare("Fit all training, score Winter 2025 (thresholds from Summer 2025)", winter, variants_for(train),
                   summer25, "entry model")

    no_support = [f for f in F if f not in ("g_support", "g_support_phase3")]
    addition("5c. Genetic support by evidence source", by_source, extras.BY_SOURCE,
             lambda fit_q: {"entry model": (fit_q, F, None),
                            "+ support by source": (fit_q, F + extras.BY_SOURCE, None),
                            "support by source instead of overall support": (fit_q, no_support + extras.BY_SOURCE, None)})
    addition("5d. Genetic support through parent and child disease terms", related, extras.RELATED,
             lambda fit_q: {"entry model": (fit_q, F, None),
                            "+ support on a parent or child term": (fit_q, F + extras.RELATED, None)})


if __name__ == "__main__":
    main()
