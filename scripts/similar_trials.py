"""For each trial of a live round, the most similar past trials and how they came out. Needs scikit-learn.

    python scripts/export_tables.py           # where the store is
    python scripts/similar_trials.py          # writes data/derived/similar_trials_winter27.json
    python scripts/similar_trials.py --check  # does "how similar trials came out" help the entry model?

Similarity: cosine between TF-IDF vectors of title, conditions and
interventions (words and word pairs). Past trials are the training set and
the three completed rounds, all with known answers; none of them is in the
live round. The file feeds the language-model step (scripts/run_agent.py),
which shows the model up to five similar trials with their results. This is
the idea behind the retrieval prompts in CT Open's own repository.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

import entry_checks as ec
import text_check as tc
from target_asof import entry, model, textfeat

ANSWER = {"Endpoint": {0: "endpoint met", 1: "endpoint not met"},
          "Superiority": {0: "treatment significantly better", 1: "treatment not significantly better"},
          "ComparativeEffect": {0: "treatment significantly better", 1: "treatment significantly worse",
                                2: "no significant difference"}}
TEXT = ["title", "conditions", "interventions"]


def trial_docs(q: pd.DataFrame) -> pd.Series:
    t = q.drop_duplicates("nct_id").set_index("nct_id")
    return (t["title"] + " ; " + t["conditions"] + " ; " + t["interventions"]).fillna("")


def neighbours(past: pd.DataFrame, new: pd.DataFrame, k: int, floor: float) -> dict[str, list[tuple[str, float]]]:
    """Per new trial, up to `k` past trials with similarity of at least `floor`, most similar first."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    past_docs, new_docs = trial_docs(past), trial_docs(new)
    vec = TfidfVectorizer(sublinear_tf=True, min_df=2, ngram_range=(1, 2), stop_words="english")
    P = vec.fit_transform(past_docs)
    N = vec.transform(new_docs)
    out = {}
    for start in range(0, N.shape[0], 500):
        sims = (N[start:start + 500] @ P.T).toarray()
        for row, nct in zip(sims, new_docs.index[start:start + 500]):
            top = np.argsort(-row)[:k]
            out[nct] = [(past_docs.index[j], float(row[j])) for j in top if row[j] >= floor]
    return out


def share_feature(past: pd.DataFrame, new: pd.DataFrame, near: dict) -> pd.Series:
    """Per question of `new`: similarity-weighted share of a) among the similar trials' questions of the same type.

    Returned as log-odds, 0 when no similar trial has a question of that type.
    """
    won = (past["answer_idx"].astype(int) == 0).astype(float)
    per = past.assign(won=won).groupby(["nct_id", "category"])["won"].mean().to_dict()
    values = []
    for nct, cat in zip(new["nct_id"], new["category"]):
        a = n = 0.0
        for other, sim in near.get(nct, []):
            share = per.get((other, cat))
            if share is not None:
                a, n = a + sim * share, n + sim
        p = (a + 0.5) / (n + 1.0) if n else 0.5
        values.append(float(np.log(p / (1 - p))))
    return pd.Series(values, index=new.index)


def describe(past: pd.DataFrame, nct: str, sim: float, max_results: int) -> dict:
    rows = past[past["nct_id"] == nct]
    first = rows.iloc[0]
    phase = [name for name, col in (("phase 1", "r_phase1"), ("phase 2", "r_phase2"), ("phase 3", "r_phase3")) if first[col] == 1]
    clip = lambda text, n: str(text)[:n] + ("..." if len(str(text)) > n else "")
    primary_first = rows.sort_values("q_primary", ascending=False)
    results = [{"measure": clip(str(r["measure_text"]).split(" ; ")[0], 140),
                "primary": bool(r["q_primary"]), "result": ANSWER[r["category"]][int(r["answer_idx"])]}
               for r in primary_first.head(max_results).to_dict("records")]
    return {"nct_id": nct, "similarity": round(sim, 2), "title": clip(first["title"].split(" ; ")[0], 220),
            "phase": phase, "industry_sponsor": bool(first["r_industry"]), "conditions": clip(first["conditions"], 160),
            "interventions": clip(first["interventions"], 160), "n_questions": len(rows),
            "share_answered_a": round(float((rows["answer_idx"].astype(int) == 0).mean()), 2), "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tables", default="data/derived")
    parser.add_argument("--round", default="winter27")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--floor", type=float, default=0.15, help="smallest similarity that counts as similar")
    parser.add_argument("--max-results", type=int, default=6, help="questions shown per similar trial")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    t = tc.load(args.tables)
    train, winter, summer25 = t["train"], t["winter25"], t["summer25"]

    if args.check:
        pd.set_option("display.width", 250)
        early, late = (p.reset_index(drop=True) for p in model.time_split(train, 0.2))
        F = textfeat.FEATURES
        for title, fit_q, others in (("Fit early training, score held-out training", early, {"eval": late}),
                                     ("Fit all training, score Winter 2025", train, {"eval": winter, "ref": summer25})):
            fit_t, o = textfeat.add(fit_q, others)
            # For the fitted rows a trial may not be its own neighbour: ask for one more and drop itself.
            own = neighbours(fit_t, fit_t, args.k + 1, args.floor)
            own = {n: [(m, s) for m, s in near if m != n][:args.k] for n, near in own.items()}
            fit_t["k_share"] = share_feature(fit_t, fit_t, own)
            near = {name: neighbours(fit_t, o[name], args.k, args.floor) for name in o}
            for name in o:
                o[name]["k_share"] = share_feature(fit_t, o[name], near[name])
            ev = o["eval"]
            found = pd.Series([len(v) > 0 for v in near["eval"].values()])
            print(f"\n== {title}: {found.mean():.0%} of trials have at least one similar past trial")
            print("the similar-trials share alone:", {k: round(v, 3) for k, v in ec.aucs(ev, ev["k_share"]).items()})
            rows, scores = [], {}
            for name, feats in (("entry + text", F), ("+ similar trials' share of a)", F + ["k_share"])):
                scores[name] = entry.score(entry.fit(fit_t, feats), ev)
                rows.append({"model": name, **ec.aucs(ev, scores[name])})
            print(pd.DataFrame(rows).round(3).to_string(index=False))
            print("   mean AUC change:", ec.bootstrap(ev, scores["entry + text"], scores["+ similar trials' share of a)"], ec.mean_auc))
        return

    known = ["train", "winter25", "summer25", "summer26"]
    if args.round == "summer26":     # the check of scripts/agent_check.py: only rounds that read out earlier
        known = ["train", "winter25", "summer25"]
    past = pd.concat([t[k] for k in known if k != args.round], ignore_index=True)
    new = t[args.round]
    assert not set(past["nct_id"]) & set(new["nct_id"])
    near = neighbours(past, new, args.k, args.floor)
    out = {nct: [describe(past, other, sim, args.max_results) for other, sim in found] for nct, found in near.items()}
    path = f"{args.tables}/similar_trials_{args.round}.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(out, handle)
    counts = pd.Series([len(v) for v in out.values()])
    print(f"{len(out)} trials -> {path}; with at least one similar past trial: {(counts > 0).mean():.0%}; "
          f"mean number shown: {counts.mean():.1f}")


if __name__ == "__main__":
    main()
