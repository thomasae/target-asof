"""Reproduce the tables in docs/RESULTS.md (22 November 2026).

Run from the project root, with the store built and CT Open cloned next to it:

    python scripts/first_findings.py --ctopen ../CT_Open/datasets --db target_asof.sqlite
"""

from __future__ import annotations

import argparse
import math

import pandas as pd

from target_asof import ctopen
from target_asof.store import Store


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--db", default="target_asof.sqlite")
    args = parser.parse_args()
    root = args.ctopen.rstrip("/") + "/"

    sets = {
        "train": ctopen.load(*[root + f"Train_2025_part{i}.pickle" for i in (1, 2, 3)]),
        "winter": ctopen.load(root + "Winter_2025.pickle"),
        "summer": ctopen.load(root + "Summer_2025.pickle"),
    }
    q = pd.concat([ctopen.questions(b).assign(set=name) for name, b in sets.items()])
    q["positive"] = q["answer_idx"] == 0
    superiority = q[q["category"] == "Superiority"]

    print("== Share positive, 'treatment beats comparator' questions")
    print(superiority.groupby("set")["positive"].agg(["size", "sum", "mean"]).round(3).to_string())

    print("\n== The same by trial id prefix (a rough measure of trial age)")
    number = superiority["nct_id"].str[3:].astype(int)
    era = pd.cut(number, [0, 1e6, 2e6, 3e6, 4e6, 5e6, 9e7],
                 labels=["NCT00", "NCT01", "NCT02", "NCT03", "NCT04", "NCT05+"])
    by_era = superiority.assign(era=era).groupby(["set", "era"], observed=True)["positive"]
    print(by_era.agg(["size", "mean"]).round(3).unstack("set").to_string())

    store = Store(args.db)
    support = ctopen.genetic_support(store, q["nct_id"])
    q = q.merge(support, on="nct_id")

    print("\n== Trials by genetic support at trial start")
    trials = q.drop_duplicates("nct_id")
    print(trials.groupby(["set", "support"]).size().unstack(fill_value=0).to_string())

    print("\n== Trial-level success by support (at least half of superiority questions positive)")
    per_trial = (
        q[q["category"] == "Superiority"]
        .groupby(["set", "nct_id", "support"])["positive"].mean().reset_index()
    )
    per_trial["success"] = per_trial["positive"] >= 0.5
    print(per_trial.groupby(["set", "support"])["success"].agg(["size", "sum", "mean"]).round(3).to_string())

    print("\n== Odds ratio, supported versus linked without support")
    for name in sets:
        x = per_trial[per_trial["set"] == name]
        a = int((x["success"] & (x["support"] == "yes")).sum())
        b = int((~x["success"] & (x["support"] == "yes")).sum())
        c = int((x["success"] & (x["support"] == "no")).sum())
        d = int((~x["success"] & (x["support"] == "no")).sum())
        if min(a, b, c, d) == 0:
            print(f"{name}: a cell is empty ({a}, {b}, {c}, {d})")
            continue
        odds = (a * d) / (b * c)
        se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
        low, high = math.exp(math.log(odds) - 1.96 * se), math.exp(math.log(odds) + 1.96 * se)
        print(f"{name}: {a}/{a + b} vs {c}/{c + d}, odds ratio {odds:.2f} (95% CI {low:.2f} to {high:.2f})")


if __name__ == "__main__":
    main()
