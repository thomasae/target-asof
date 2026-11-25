"""Random forest against the entry's logistic regression, same features, same answer rule.

    python scripts/forest_check.py --export     # writes data/derived/entry_tables.csv.gz (no scikit-learn needed)
    python scripts/forest_check.py              # held-out training and Winter 2025 (needs scikit-learn)
    python scripts/forest_check.py --final forest    # also Summer 2026, only for the model adopted (or: average)

The forest (`target_asof.forest`) gives the same kind of score as
`target_asof.entry`: the chance that option a) is right. The average is the
mean of the two chances. Choices use the entry's rule: thresholds from a
reference round. Leaf size is chosen on held-out training.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

import entry_checks as ec
from target_asof import ctopen, entry, forest, model

TABLES = "data/derived/entry_tables.csv.gz"


def export(args) -> None:
    t = ec.load_tables(args.ctopen, args.db, args.cache)
    t["summer26"] = t["summer26"]()
    keep = ["nct_id", "category", "n_options", "answer_idx", "support"] + entry.FEATURES
    out = pd.concat([v[keep].assign(round=k) for k, v in t.items()], ignore_index=True)
    out.to_csv(args.tables, index=False)
    print(f"{len(out)} questions -> {args.tables}")


def forest_scores(fit_q, eval_q, leaf: int, seed: int = 0) -> pd.Series:
    return forest.score(forest.fit(fit_q, leaf=leaf, seed=seed), eval_q)


def report(title, eval_q, reference, scorers: dict, base: str) -> None:
    """`scorers`: name -> function(fit-independent) returning (scores on eval_q, scores on reference)."""
    print(f"\n-- {title}")
    rows, kept = [], {}
    for name, (s_eval, s_ref) in scorers.items():
        kept[name] = s_eval
        choice = entry.choose(eval_q, s_eval, entry.thresholds(reference, s_ref))
        rows.append({"model": name, **ec.aucs(eval_q, s_eval), **ec.f1s(eval_q, choice)})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    for name in scorers:
        if name != base:
            print(f"   mean AUC, {name} minus {base}: {ec.bootstrap(eval_q, kept[base], kept[name], ec.mean_auc)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tables", default=TABLES)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--ctopen", default="../CT_Open")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--leaf", type=int, help="leaf size (default: chosen on held-out training)")
    parser.add_argument("--final", choices=["forest", "average"],
                        help="score Summer 2026 once, for the one model that was adopted")
    args = parser.parse_args()
    if args.export:
        export(args)
        return
    pd.set_option("display.width", 250)
    all_q = pd.read_csv(args.tables)
    t = {k: g.drop(columns="round").reset_index(drop=True) for k, g in all_q.groupby("round")}
    train, winter, summer25 = t["train"], t["winter25"], t["summer25"]
    early, late = (part.reset_index(drop=True) for part in model.time_split(train, 0.2))

    print("== Leaf size, fit early training, score held-out training")
    rows = []
    for leaf in (1, 5, 10, 20, 50, 100):
        rows.append({"min_samples_leaf": leaf, **ec.aucs(late, forest_scores(early, late, leaf))})
    sweep = pd.DataFrame(rows)
    sweep["mean"] = sweep.filter(like="AUC").mean(axis=1)
    print(sweep.round(3).to_string(index=False))
    leaf = args.leaf or int(sweep.loc[sweep["mean"].idxmax(), "min_samples_leaf"])
    print(f"leaf size used below: {leaf}")
    seeds = [ec.mean_auc(late, forest_scores(early, late, leaf, seed)) for seed in range(5)]
    print(f"mean AUC over 5 seeds: {min(seeds):.3f} to {max(seeds):.3f}")

    def three(fit_q, eval_q, reference, reference_in_fit=None):
        """Scores on `eval_q` and on `reference` for the three models.

        `reference_in_fit`: the reference rows' index in `fit_q` when the reference round is
        part of the fit. The forest's reference scores are then out-of-bag.
        """
        fitted_lr, fitted_rf = entry.fit(fit_q), forest.fit(fit_q, leaf=leaf)
        lr = (entry.score(fitted_lr, eval_q), entry.score(fitted_lr, reference))
        if reference_in_fit is None:
            rf_ref = forest.score(fitted_rf, reference)
        else:
            rf_ref = forest.out_of_bag(fitted_rf, reference_in_fit).reset_index(drop=True)
        rf = (forest.score(fitted_rf, eval_q), rf_ref)
        mix = (forest.average(lr[0], rf[0]), forest.average(lr[1], rf[1]))
        return {"logistic regression (entry)": lr, "random forest": rf, "average of the two": mix}

    base = "logistic regression (entry)"
    report("Fit early training, score held-out training (thresholds from early training, out-of-bag for the forest)",
           late, early, three(early, late, early, early.index), base)
    report("Fit all training, score Winter 2025 (thresholds from Summer 2025)", winter, summer25,
           three(train, winter, summer25), base)
    fit_q = pd.concat([train, summer25], ignore_index=True)
    report("Fit training + Summer 2025, score Winter 2025 (thresholds from Summer 2025, out-of-bag for the forest)",
           winter, summer25, three(fit_q, winter, summer25, fit_q.index[len(train):]), base)

    if args.final:
        summer26 = t["summer26"]
        fit_q = pd.concat([train, winter, summer25], ignore_index=True)
        reference = pd.concat([winter, summer25], ignore_index=True)
        models = three(fit_q, summer26, reference, fit_q.index[len(train):])
        name = {"forest": "random forest", "average": "average of the two"}[args.final]
        report("Final, once: fit training + Winter 2025 + Summer 2025, score Summer 2026", summer26, reference,
               {name: models[name]}, name)
        choice = entry.choose(summer26, models[name][0], entry.thresholds(reference, models[name][1]))
        scored = ctopen.score_choices(summer26.assign(choice_idx=choice))
        print("   mean balanced accuracy:", round(100 * scored["overall"]["Balanced_Accuracy"], 1))


if __name__ == "__main__":
    main()
