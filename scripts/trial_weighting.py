"""Does counting every trial once (instead of every question once) help? And a decision rule.

Two questions from docs/PLAN.md (M4):

1. Weight trials equally when fitting, check on the held-out training trials.
2. A decision rule for macro-F1 and balanced accuracy, which collapse when
   every question gets the majority answer.

    python scripts/trial_weighting.py --ctopen ../CT_Open/datasets

Modelling choices are made on the held-out fifth of training. Winter 2025 is
shown as a second look. Summer 2025 is only scored with --final.
Needs data/derived/support_26.09.csv (written by scripts/combined_model.py).
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from target_asof import ctopen, model

SUPPORT = ["support_yes", "support_none"]


def confidences(fit_q, eval_q, features, weighting, shift_to=None, balanced=False):
    """Confidence rows (numpy, one per question of `eval_q`) and the base rate used."""
    m = model.fit(fit_q, "support", 1.0 if features else 0.0, features, weighting)
    # Base rate the fitted model implies: its own intercept-only fit.
    base = model.fit(fit_q, "support", 0.0, [], weighting)
    out = np.zeros((len(eval_q), 3))
    position = pd.Series(range(len(eval_q)), index=eval_q.index)
    for cat, group in eval_q.groupby("category"):
        X = model.design(group, "support", features)
        probs = model.predict_softmax(X, m["weights"][cat])
        rate = model.predict_softmax(np.ones((1, 1)), base["weights"][cat])[0]
        if shift_to is not None:
            probs = model.shift_priors(probs, rate, shift_to[cat])
            rate = shift_to[cat]
        if balanced:
            probs = model.balanced_confidences(probs, rate)
        out[position[group.index].to_numpy(), :probs.shape[1]] = probs
    return out


def scores(conf, q):
    """Cross-entropy per question and per trial, macro-F1 and balanced accuracy (mean over types)."""
    truth = q["answer_idx"].to_numpy(int)
    loss = pd.Series(-np.log(np.clip(conf[np.arange(len(q)), truth], 1e-12, 1)), index=q.index)
    pred = conf.argmax(axis=1)
    w = model.trial_weights(q)
    rows = {}
    for cat, group in q.groupby("category"):
        i = q.index.get_indexer(group.index)
        rows[cat] = {
            "CE per question": loss.loc[group.index].mean(),
            "CE per trial": np.average(loss.loc[group.index], weights=w.loc[group.index]),
            "Macro-F1": ctopen._macro_f1(truth[i].tolist(), pred[i].tolist()),
            "Balanced accuracy": ctopen._balanced_accuracy(truth[i].tolist(), pred[i].tolist()),
        }
    table = pd.DataFrame(rows).T
    overall = table.mean().to_dict()
    overall["CE per question, superiority"] = table.loc["Superiority", "CE per question"]
    overall["CE per trial, superiority"] = table.loc["Superiority", "CE per trial"]
    sup = (q["category"] == "Superiority").to_numpy()
    overall["AUC superiority"] = model.auc(conf[sup, 0], truth[sup] == 0)
    return overall


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--support-csv", default="data/derived/support_26.09.csv")
    parser.add_argument("--holdout", type=float, default=0.2)
    parser.add_argument("--final", action="store_true", help="also score Summer 2025 (once per finished model)")
    args = parser.parse_args()
    root = args.ctopen.rstrip("/") + "/"
    support = pd.read_csv(args.support_csv)

    def load(*names):
        b = ctopen.load(*[root + n + ".pickle" for n in names])
        return ctopen.questions(b).merge(support, on="nct_id", how="left").reset_index(drop=True)

    train = load("Train_2025_part1", "Train_2025_part2", "Train_2025_part3")
    winter = load("Winter_2025")
    early, late = model.time_split(train, args.holdout)
    early, late = early.reset_index(drop=True), late.reset_index(drop=True)

    print("== Questions per trial (all types together)")
    for name, q in [("training", train), ("winter", winter)]:
        n = q.groupby("nct_id").size()
        print(f"{name}: median {n.median():.0f}, mean {n.mean():.1f}, 90th percentile {n.quantile(0.9):.0f}, "
              f"max {n.max()}; top 10% of trials hold {n.sort_values().tail(len(n) // 10).sum() / n.sum():.0%} of questions")

    print("\n== 1. Weighting. Fit on early training, score on held-out training")
    rows = []
    for features, flabel in (([], "answer frequencies"), (SUPPORT, "support")):
        for weighting in ("question", "trial"):
            s = scores(confidences(early, late, features, weighting), late)
            rows.append({"features": flabel, "fit counts each": weighting, **s})
    cols = ["features", "fit counts each", "CE per question", "CE per trial",
            "CE per question, superiority", "CE per trial, superiority", "AUC superiority"]
    with pd.option_context("display.width", 250):
        print(pd.DataFrame(rows)[cols].round(4).to_string(index=False))

    print("\n== 1b. Same, fit on all training, score on Winter 2025 (base rate differs, see RESULTS.md)")
    rows = []
    for features, flabel in (([], "answer frequencies"), (SUPPORT, "support")):
        for weighting in ("question", "trial"):
            s = scores(confidences(train, winter, features, weighting), winter)
            rows.append({"features": flabel, "fit counts each": weighting, **s})
    with pd.option_context("display.width", 250):
        print(pd.DataFrame(rows)[cols].round(4).to_string(index=False))

    print("\n== 2. Decision rule (support model). 'most likely' = highest probability; "
          "'balanced' = most raised above its base rate")
    rows = []
    for name, fit_q, eval_q in (("held-out training", early, late), ("winter", train, winter)):
        for weighting in ("question", "trial"):
            for balanced in (False, True):
                s = scores(confidences(fit_q, eval_q, SUPPORT, weighting, balanced=balanced), eval_q)
                rows.append({"evaluate": name, "fit counts each": weighting,
                             "rule": "balanced" if balanced else "most likely",
                             "Macro-F1": s["Macro-F1"], "Balanced accuracy": s["Balanced accuracy"],
                             "CE per question": s["CE per question"]})
    with pd.option_context("display.width", 250):
        print(pd.DataFrame(rows).round(4).to_string(index=False))

    if args.final:
        summer = load("Summer_2025")
        to_winter = model.answer_frequencies(winter)
        print("\n== Final check, Summer 2025. Fit on all training, shifted to Winter's answer frequencies")
        rows = []
        for features, flabel in (([], "answer frequencies"), (SUPPORT, "support")):
            for weighting in ("question", "trial"):
                for balanced in (False, True):
                    s = scores(confidences(train, summer, features, weighting, to_winter, balanced), summer)
                    rows.append({"features": flabel, "fit counts each": weighting,
                                 "rule": "balanced" if balanced else "most likely",
                                 "Macro-F1": s["Macro-F1"], "Balanced accuracy": s["Balanced accuracy"],
                                 "CE per question": s["CE per question"], "CE per trial": s["CE per trial"]})
        with pd.option_context("display.width", 250):
            print(pd.DataFrame(rows).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
