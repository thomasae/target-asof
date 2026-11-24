"""Hold out the most recent fifth of CT Open's training trials and validate there.

The live test rounds (Winter and Summer 2025) are then used only once, for
the final check, instead of for every modelling choice.

    python scripts/validation_split.py --ctopen ../CT_Open/datasets

Needs data/derived/support_26.09.csv (written by scripts/combined_model.py).
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from target_asof import ctopen, model

BASE = ["support_yes", "support_none"]
ERA = ["era_NCT04", "era_NCT05+"]
CHOICES = {"answer frequencies": None, "support": BASE, "age": ERA, "support+age": BASE + ERA}


def evaluate(fit_q: pd.DataFrame, eval_q: pd.DataFrame, features, l2: float, shift: bool = False):
    """Cross-entropy per question type and overall, plus superiority AUC."""
    if features is None:
        freq = model.answer_frequencies(fit_q)
        conf = pd.Series([list(freq[c]) for c in eval_q["category"]], index=eval_q.index)
    else:
        m = model.fit(fit_q, "support", l2, features)
        if shift:
            conf = model.predict(m, eval_q, model.answer_frequencies(fit_q), model.answer_frequencies(eval_q))
        else:
            conf = model.predict(m, eval_q)
    p_right = np.array([max(c[a], 1e-12) for c, a in zip(conf, eval_q["answer_idx"])])
    loss = pd.Series(-np.log(p_right), index=eval_q.index)
    by_type = loss.groupby(eval_q["category"]).mean()
    sup = eval_q["category"] == "Superiority"
    p_yes = [c[0] for c in conf[sup]]
    return {**{f"CE {k}": v for k, v in by_type.items()}, "CE overall": by_type.mean(),
            "AUC superiority": model.auc(p_yes, eval_q.loc[sup, "answer_idx"] == 0)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--support-csv", default="data/derived/support_26.09.csv")
    parser.add_argument("--holdout", type=float, default=0.2)
    args = parser.parse_args()
    root = args.ctopen.rstrip("/") + "/"
    support = pd.read_csv(args.support_csv)

    def load(*names):
        b = ctopen.load(*[root + n + ".pickle" for n in names])
        return ctopen.questions(b).merge(support, on="nct_id", how="left")

    train = load("Train_2025_part1", "Train_2025_part2", "Train_2025_part3")
    live = {"winter": load("Winter_2025"), "summer": load("Summer_2025")}
    early, late = model.time_split(train, args.holdout)

    print(f"== Split: {early['nct_id'].nunique()} early trials, {late['nct_id'].nunique()} held out "
          f"(ids from {min(late['nct_id'], key=lambda n: int(n[3:]))})")
    for name, q in [("early", early), ("held out", late)] + list(live.items()):
        s = q[q["category"] == "Superiority"]
        print(f"{name}: share positive (superiority) {float((s['answer_idx'] == 0).mean()):.3f}, "
              f"support at start {float((q.drop_duplicates('nct_id')['support'] == 'yes').mean()):.3f}")

    print("\n== Penalty choice on the held-out part (support+age)")
    for l2 in (0.1, 1.0, 10.0, 100.0):
        r = evaluate(early, late, BASE + ERA, l2)
        print(f"l2={l2:>6}: CE overall {r['CE overall']:.4f}, AUC superiority {r['AUC superiority']:.3f}")

    rows = []
    for label, feats in CHOICES.items():
        rows.append({"fit": "early training", "evaluate": "held-out training", "features": label,
                     **evaluate(early, late, feats, 1.0)})
    for test_name, q in live.items():
        for label, feats in CHOICES.items():
            rows.append({"fit": "all training", "evaluate": test_name, "features": label,
                         **evaluate(train, q, feats, 1.0)})
    print("\n== Validation and live sets (l2 = 1)")
    with pd.option_context("display.width", 200):
        print(pd.DataFrame(rows).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
