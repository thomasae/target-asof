"""Combined model and hindsight comparison (M4). Tables for docs/RESULTS.md.

Run from the project root, with the store built and CT Open cloned next to it:

    python scripts/combined_model.py --ctopen ../CT_Open/datasets --db target_asof.sqlite

Support per trial takes about a minute to compute from the store. Pass
--support-csv to reuse a saved table (it is written there if missing).
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from target_asof import ctopen, model
from target_asof.store import Store

METRICS = ["Weighted_Accuracy", "Macro-F1", "Cross_Entropy"]


def odds_ratio(per_trial: pd.DataFrame, column: str) -> str:
    x = per_trial
    a = int((x["success"] & (x[column] == "yes")).sum())
    b = int((~x["success"] & (x[column] == "yes")).sum())
    c = int((x["success"] & (x[column] == "no")).sum())
    d = int((~x["success"] & (x[column] == "no")).sum())
    if min(a, b, c, d) == 0:
        return f"{a}/{a + b} vs {c}/{c + d}, a cell is empty"
    value = (a * d) / (b * c)
    se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    low, high = (math.exp(math.log(value) + z * se) for z in (-1.96, 1.96))
    return f"{a}/{a + b} vs {c}/{c + d}, OR {value:.2f} ({low:.2f} to {high:.2f})"


def question_loss(q: pd.DataFrame) -> pd.DataFrame:
    """Per question: trial, category, and minus log of the probability given to the right answer."""
    p = [max(c[a] / sum(c), 1e-12) for c, a in zip(q["confidences"], q["answer_idx"])]
    return pd.DataFrame({"nct_id": q["nct_id"].to_numpy(), "category": q["category"].to_numpy(),
                         "loss": -np.log(p)})


def bootstrap_difference(a: pd.DataFrame, b: pd.DataFrame, n: int = 2000, seed: int = 0):
    """Overall cross-entropy of `a` minus `b`, resampling whole trials. Median and 95% interval.

    Overall means the average over question types of the per-type mean, as CT Open reports.
    """
    la, lb = question_loss(a), question_loss(b)
    la["diff"] = la["loss"].to_numpy() - lb["loss"].to_numpy()
    per_trial = la.groupby(["nct_id", "category"])["diff"].agg(["sum", "size"]).reset_index()
    trial_ids = per_trial["nct_id"].unique()
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n):
        pick = pd.Series(rng.choice(trial_ids, len(trial_ids), replace=True)).value_counts()
        w = per_trial["nct_id"].map(pick).fillna(0)
        sums = (per_trial["sum"] * w).groupby(per_trial["category"]).sum()
        sizes = (per_trial["size"] * w).groupby(per_trial["category"]).sum()
        values.append(float((sums / sizes).mean()))
    return tuple(np.percentile(values, [2.5, 50, 97.5]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--support-csv", default="data/derived/support_26.09.csv")
    parser.add_argument("--l2", type=float, default=1.0)
    args = parser.parse_args()
    root = args.ctopen.rstrip("/") + "/"

    sets = {
        "train": ctopen.load(*[root + f"Train_2025_part{i}.pickle" for i in (1, 2, 3)]),
        "winter": ctopen.load(root + "Winter_2025.pickle"),
        "summer": ctopen.load(root + "Summer_2025.pickle"),
    }
    qs = {name: ctopen.questions(b) for name, b in sets.items()}

    cache = Path(args.support_csv)
    if cache.exists():
        support = pd.read_csv(cache)
    else:
        ids = pd.concat([q["nct_id"] for q in qs.values()])
        support = ctopen.genetic_support(Store(args.db), ids)
        cache.parent.mkdir(parents=True, exist_ok=True)
        support.to_csv(cache, index=False)
    qs = {name: q.merge(support, on="nct_id", how="left") for name, q in qs.items()}

    # ---- hindsight: support at start versus support today -----------------
    print("== Trials by genetic support, at start and today (26.09 record)")
    for name, q in qs.items():
        t = q.drop_duplicates("nct_id")
        linked = t[t["support"] != "none linked"]
        print(f"{name}: {len(t)} trials, {len(linked)} linked; "
              f"support at start {int((linked['support'] == 'yes').sum())}, "
              f"today {int((linked['support_today'] == 'yes').sum())}")

    print("\n== Trial success by support (at least half of superiority questions positive)")
    for name, q in qs.items():
        sup = q[q["category"] == "Superiority"].copy()
        sup["positive"] = sup["answer_idx"] == 0
        per_trial = sup.groupby(["nct_id", "support", "support_today"])["positive"].mean().reset_index()
        per_trial["success"] = per_trial["positive"] >= 0.5
        print(f"{name}  at start: {odds_ratio(per_trial, 'support')}")
        print(f"{name}  today:    {odds_ratio(per_trial, 'support_today')}")
        gained = per_trial[(per_trial["support"] == "no") & (per_trial["support_today"] == "yes")]
        never = per_trial[(per_trial["support"] == "no") & (per_trial["support_today"] == "no")]
        print(f"{name}  support gained after start: {int(gained['success'].sum())}/{len(gained)} "
              f"succeeded; never supported: {int(never['success'].sum())}/{len(never)}")

    # ---- models -------------------------------------------------------------
    train_freq = model.answer_frequencies(qs["train"])
    variants = {}
    frames = {}

    def add(label, test_name, confidences):
        q = qs[test_name].copy()
        q["confidences"] = confidences
        scores = ctopen.score(ctopen.predictions_from_frame(q), sets[test_name])
        variants[(test_name, label)] = scores
        frames[(test_name, label)] = q

    base = ["support_yes", "support_none"]
    era = ["era_NCT04", "era_NCT05+"]
    fitted = {
        "support": model.fit(qs["train"], "support", args.l2, base),
        "era": model.fit(qs["train"], "support", args.l2, era),
        "support+era": model.fit(qs["train"], "support", args.l2, base + era),
        "support+era, today's evidence (leaks)": model.fit(qs["train"], "support_today", args.l2, base + era),
    }
    previous = {"summer": "winter"}  # Winter 2025 has no earlier round in CT Open's data
    for test_name in ("winter", "summer"):
        q = qs[test_name]
        add("answer frequencies, training", test_name,
            [list(train_freq[c]) for c in q["category"]])
        for label, m in fitted.items():
            add(f"model on training: {label}", test_name, model.predict(m, q).tolist())
        prev = previous.get(test_name)
        if prev:
            prev_freq = model.answer_frequencies(qs[prev])
            add(f"answer frequencies, {prev}", test_name, [list(prev_freq[c]) for c in q["category"]])
            for label, m in fitted.items():
                add(f"model on training: {label}, shifted to {prev}", test_name,
                    model.predict(m, q, shift_from=train_freq, shift_to=prev_freq).tolist())
            m_prev = model.fit(qs[prev], "support", args.l2, base + era)
            add(f"model on {prev}: support+era", test_name, model.predict(m_prev, q).tolist())

    print("\n== Scores (average over the three question types, as CT Open reports)")
    rows = []
    for (test_name, label), s in variants.items():
        rows.append({"test": test_name, "variant": label,
                     **{m: round(s["overall"][m], 4) for m in METRICS},
                     "Superiority CE": round(s["Superiority"]["Cross_Entropy"], 4)})
    with pd.option_context("display.width", 200, "display.max_colwidth", 80):
        print(pd.DataFrame(rows).to_string(index=False))

    print("\n== Bootstrap over trials (2,000 resamples): change in cross-entropy, Summer 2025")
    reference = ("summer", "answer frequencies, winter")
    for label in ("model on training: support+era, shifted to winter", "model on winter: support+era"):
        low, mid, high = bootstrap_difference(frames[("summer", label)], frames[reference])
        print(f"{label}  minus  {reference[1]}: {mid:+.4f} (95% interval {low:+.4f} to {high:+.4f})")

    print("\n== Coefficients, model on training, support+era (log-odds of each option vs option 0)")
    for cat, W in fitted["support+era"]["weights"].items():
        frame = pd.DataFrame(W[:, 1:], index=["intercept"] + base + era,
                             columns=[f"option {i}" for i in range(1, W.shape[1])])
        print(cat)
        print(frame.round(3).to_string())


if __name__ == "__main__":
    main()
