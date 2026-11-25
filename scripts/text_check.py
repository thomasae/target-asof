"""Do the words of a trial's record and of the question help the entry model?

    python scripts/export_tables.py      # where the store is; writes data/derived/*.csv.gz
    python scripts/text_check.py         # needs scikit-learn

CT Open's own baselines use text embeddings of the endpoint, the comparator
arm and the conditions. This is the plain version of that idea: for each
text field, a TF-IDF bag of words and word pairs, and a penalised logistic
regression from it to "option a) is right". That model's prediction becomes
one extra feature of the entry model (`t_<field>`, see `target_asof.textfeat`).

Fields are added one at a time, compared with the entry model on held-out
training and on Winter 2025 (thresholds from Summer 2025). Summer 2026 and
the live round are not read.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

import entry_checks as ec
from target_asof import entry, forest, model, textfeat

QUESTION_FIELDS = ["measure_text", "options_text"]
TRIAL_FIELDS = ["title", "conditions", "interventions", "arms", "summary"]
# The fields whose gain on held-out training is clear of zero when added alone (2026-11-24).
CHOSEN = textfeat.FIELDS
TEXT_FEATURES = textfeat.COLUMNS

def load(folder: str) -> dict[str, pd.DataFrame]:
    q = pd.read_csv(f"{folder}/entry_tables.csv.gz", dtype={"question_id": str})
    q = q.merge(pd.read_csv(f"{folder}/question_text.csv.gz"), on="row")
    q = q.merge(pd.read_csv(f"{folder}/trial_text.csv.gz"), on="nct_id", how="left")
    q[QUESTION_FIELDS + TRIAL_FIELDS] = q[QUESTION_FIELDS + TRIAL_FIELDS].fillna("")
    return {name: part.reset_index(drop=True) for name, part in q.groupby("round")}


def add_text(fit_q, others, fields):
    return textfeat.add(fit_q, others, fields)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tables", default="data/derived")
    parser.add_argument("--forest", action="store_true", help="also compare with a random forest on the same columns")
    args = parser.parse_args()
    pd.set_option("display.width", 250)
    t = load(args.tables)
    train, winter, summer25 = t["train"], t["winter25"], t["summer25"]
    early, late = (p.reset_index(drop=True) for p in model.time_split(train, 0.2))
    fields = QUESTION_FIELDS + TRIAL_FIELDS
    F = entry.FEATURES

    early_t, o = add_text(early, {"late": late}, fields)
    late_t = o["late"]
    train_t, o = add_text(train, {"winter": winter, "summer25": summer25}, fields)
    winter_t, summer_t = o["winter"], o["summer25"]

    print("== The text feature alone: AUC for 'a) is right'")
    rows = []
    for field in fields:
        rows.append({"field": field, **{f"held-out {k}": v for k, v in ec.aucs(late_t, late_t[f"t_{field}"]).items()},
                     **{f"Winter {k}": v for k, v in ec.aucs(winter_t, winter_t[f"t_{field}"]).items()}})
    print(pd.DataFrame(rows).round(3).to_string(index=False))

    variants = {"entry model": F}
    for field in fields:
        variants[f"+ {field}"] = F + [f"t_{field}"]
    variants["+ all seven"] = F + [f"t_{f}" for f in fields]
    variants["+ the chosen four"] = F + TEXT_FEATURES
    for title, fit_q, eval_q, ref in (("Fit early training, score held-out training", early_t, late_t, early_t),
                                      ("Fit all training, score Winter 2025 (thresholds from Summer 2025)",
                                       train_t, winter_t, summer_t)):
        ec.compare(title, eval_q, {name: (fit_q, feats, None) for name, feats in variants.items()}, ref, "entry model")

    if args.forest:
        print("\n== Random forest on the entry features plus all seven text features (mean AUC, F1)")
        feats = F + [f"t_{f}" for f in fields]
        for title, fit_q, eval_q in (("held-out training", early_t, late_t), ("Winter 2025", train_t, winter_t)):
            for name, cols in (("forest, entry features", F), ("forest, + all seven", feats)):
                s = forest.score(forest.fit(fit_q, cols), eval_q)
                print(f"{title:18s} {name:26s}", {k: round(v, 3) for k, v in ec.aucs(eval_q, s).items()})


if __name__ == "__main__":
    main()
