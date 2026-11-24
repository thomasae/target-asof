"""Registry features: do they close the gap to CT Open's traditional baselines?

    python scripts/registry_check.py            # held-out training and Winter 2025
    python scripts/registry_check.py --final    # also Summer 2026, once per finished model

Needs ../CT_Open/live/registry_records.jsonl (scripts/fetch_registry.py).
Feature sets and the penalty are chosen on held-out training trials.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from target_asof import ctopen, features, model, regfeat, registry

R = regfeat
SETS = {
    "majority answer": [],
    "genetics only": R.GENETICS,
    "registry structured": R.STRUCTURED,
    "+ question": R.STRUCTURED + R.QUESTION,
    "+ question + genetics": R.STRUCTURED + R.QUESTION + R.GENETICS,
    "+ disease area, drug class": R.STRUCTURED + R.QUESTION + R.AREA + R.DRUG,
    "+ measure text": R.STRUCTURED + R.QUESTION + R.AREA + R.DRUG + R.MEASURE,
    "+ genetics (all)": R.STRUCTURED + R.QUESTION + R.AREA + R.DRUG + R.MEASURE + R.GENETICS,
}
CATS = ["Endpoint", "Superiority", "ComparativeEffect"]


def table(paths, trials, db, cache):
    bench = ctopen.load(*paths)
    q = features.build(bench, db, cache)
    options = [opts for item in bench.values() for opts in item["question_list_of_lists"]]
    return regfeat.attach(q, trials, options)


def evaluate(fit_q, eval_q, feats, l2, rates):
    m = model.fit(fit_q, features=feats, l2=l2 if feats else 0.0)
    conf = model.predict(m, eval_q)
    truth = eval_q["answer_idx"].astype(int)
    loss = pd.Series([-np.log(max(c[a], 1e-12)) for c, a in zip(conf, truth)], index=eval_q.index)
    out = {"CE": loss.groupby(eval_q["category"]).mean().mean()}
    for cat in ("Endpoint", "Superiority"):
        rows = eval_q["category"] == cat
        out[f"AUC {cat[:3]}"] = model.auc([c[0] for c in conf[rows]], truth[rows] == 0)
    for rule, tag in (("most likely", "ML"), ("balanced", "bal")):
        scored = ctopen.score_choices(eval_q.assign(
            choice_idx=[model.choose(c, rates[cat], rule) for c, cat in zip(conf, eval_q["category"])]))
        for cat in CATS:
            if cat in scored:
                out[f"F1 {cat[:3]} {tag}"] = 100 * scored[cat]["Macro-F1"]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--l2", type=float, default=10.0)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    d, live = args.ctopen + "/datasets/", args.ctopen + "/live/"
    trials = regfeat.trial_table(registry.load(live + "registry_records.jsonl"))

    train = table([d + f"Train_2025_part{i}.pickle" for i in (1, 2, 3)], trials, args.db, args.cache)
    winter = table([d + "Winter_2025.pickle"], trials, args.db, args.cache)
    early, late = model.time_split(train, 0.2)
    pd.set_option("display.width", 250)

    print("== Penalty, all features, fit early training, score held-out training")
    for l2 in (1.0, 3.0, 10.0, 30.0, 100.0):
        r = evaluate(early, late, SETS["+ genetics (all)"], l2, model.answer_frequencies(early))
        print(f"l2={l2:>5}: CE {r['CE']:.4f}  AUC end {r['AUC End']:.3f}  AUC sup {r['AUC Sup']:.3f}")

    for title, fit_q, eval_q in (("Fit early training, score held-out training", early, late),
                                 ("Fit all training, score Winter 2025", train, winter)):
        print(f"\n== {title} (l2 = {args.l2})")
        rates = model.answer_frequencies(fit_q)
        rows = [{"features": k, **evaluate(fit_q, eval_q, v, args.l2, rates)} for k, v in SETS.items()]
        print(pd.DataFrame(rows).round(3).to_string(index=False))

    if args.final:
        summer = table([live + "summer_2026_with_answers.pickle"], trials, args.db, args.cache)
        print(f"\n== Final check: fit all training, score Summer 2026 (l2 = {args.l2})")
        rates = model.answer_frequencies(train)
        rows = [{"features": k, **evaluate(train, summer, SETS[k], args.l2, rates)}
                for k in ("majority answer", "+ question", "+ question + genetics")]
        print(pd.DataFrame(rows).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
