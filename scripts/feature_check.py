"""Which trial features help? Chosen on held-out training trials, Winter 2025 as a second look.

    python scripts/feature_check.py --ctopen ../CT_Open/datasets

Summer 2025 is not touched here. Score it once per finished model with
scripts/make_entry.py.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from target_asof import ctopen, features, model

SETS = {
    "answer frequencies": [],
    "support": model.SUPPORT,
    "phase": model.PHASE,
    "comparator": model.COMPARATOR,
    "support + phase": model.SUPPORT + model.PHASE,
    "support + phase + comparator": model.SUPPORT + model.PHASE + model.COMPARATOR,
}


def evaluate(fit_q: pd.DataFrame, eval_q: pd.DataFrame, feats: list[str]) -> dict:
    m = model.fit(fit_q, features=feats, l2=1.0 if feats else 0.0)
    conf = model.predict(m, eval_q)
    truth = eval_q["answer_idx"].astype(int)
    loss = pd.Series([-np.log(max(c[a], 1e-12)) for c, a in zip(conf, truth)], index=eval_q.index)
    by_type = loss.groupby(eval_q["category"]).mean()
    out = {f"CE {k}": v for k, v in by_type.items()}
    out["CE overall"] = by_type.mean()
    for cat, short in (("Superiority", "superiority"), ("Endpoint", "endpoint")):
        rows = eval_q["category"] == cat
        out[f"AUC {short}"] = model.auc([c[0] for c in conf[rows]], truth[rows] == 0)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    args = parser.parse_args()
    root = args.ctopen.rstrip("/") + "/"

    def load(*names):
        return features.build(ctopen.load(*[root + n + ".pickle" for n in names]), args.db, args.cache)

    train, winter = load("Train_2025_part1", "Train_2025_part2", "Train_2025_part3"), load("Winter_2025")
    early, late = model.time_split(train, 0.2)

    print("== Coverage (share of trials)")
    for name, q in (("training", train), ("winter", winter)):
        t = q.drop_duplicates("nct_id")
        phases = t["phase"].value_counts(normalize=True).round(3).to_dict()
        print(f"{name}: phase {phases}; placebo arm {t['placebo_control'].mean():.3f}; "
              f"active comparator {t['active_control'].mean():.3f}")

    print("\n== Share positive on superiority questions, training, by feature")
    sup = train[train["category"] == "Superiority"].assign(positive=lambda d: d["answer_idx"] == 0)
    for col in ("phase", "placebo_control", "active_control"):
        g = sup.groupby(col)["positive"].agg(["mean", "size"]).round(3)
        print(col, g.to_dict("index"))

    for title, fit_q, eval_q in (("Fit on early training, score on held-out training", early, late),
                                 ("Fit on all training, score on Winter 2025 (base rate differs)", train, winter)):
        print(f"\n== {title}")
        rows = [{"features": label, **evaluate(fit_q, eval_q, feats)} for label, feats in SETS.items()]
        with pd.option_context("display.width", 250):
            print(pd.DataFrame(rows).round(4).to_string(index=False))

    print("\n== Coefficients, all training, support + phase + comparator (log-odds vs option 0)")
    feats = SETS["support + phase + comparator"]
    for cat, W in model.fit(train, features=feats)["weights"].items():
        print(cat)
        print(pd.DataFrame(W[:, 1:], index=["intercept"] + feats,
                           columns=[f"option {i}" for i in range(1, W.shape[1])]).round(3).to_string())


if __name__ == "__main__":
    main()
