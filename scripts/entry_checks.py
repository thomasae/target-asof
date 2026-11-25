"""Checks behind the Winter 2027 entry: decision rule, industry feature, extra training rounds.

    python scripts/entry_checks.py            # held-out training and Winter 2025
    python scripts/entry_checks.py --final    # also Summer 2026, once per finished model

Needs ../CT_Open/live/registry_records.jsonl (scripts/fetch_registry.py).
Everything is chosen on held-out training trials and Winter 2025. Summer 2025
is used for its answer frequencies and as extra training data, never to pick
a setting. Macro-F1 is times 100.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from target_asof import ctopen, entry, features, model, regfeat, registry

CATS = ["Endpoint", "Superiority", "ComparativeEffect"]
SHORT = {"Endpoint": "end", "Superiority": "sup", "ComparativeEffect": "3way"}


def table(paths, trials, db, cache):
    return features.build_registry(ctopen.load(*paths), trials, db, cache)


def load_tables(ctopen_dir, db, cache):
    d, live = ctopen_dir + "/datasets/", ctopen_dir + "/live/"
    trials = regfeat.trial_table(registry.load(live + "registry_records.jsonl"))
    return {"train": table([d + f"Train_2025_part{i}.pickle" for i in (1, 2, 3)], trials, db, cache),
            "winter25": table([d + "Winter_2025.pickle"], trials, db, cache),
            "summer25": table([d + "Summer_2025.pickle"], trials, db, cache),
            "summer26": lambda: table([live + "summer_2026_with_answers.pickle"], trials, db, cache)}


def f1(true, pred) -> float:
    return 100 * ctopen._macro_f1(list(true), list(pred))


def aucs(q, s) -> dict:
    """Per question type: does the score rank a) answers above the others?"""
    return {f"AUC {SHORT[c]}": model.auc(s[q["category"] == c], q.loc[q["category"] == c, "answer_idx"].astype(int) == 0)
            for c in CATS if (q["category"] == c).any()}


def f1s(q, choice) -> dict:
    """Macro-F1 per question type as ct-open.net scores it (three-way: any difference against none)."""
    out = {f"F1 {SHORT[c]}": f1(ctopen.leaderboard_labels(c, q.loc[q["category"] == c, "answer_idx"]),
                               ctopen.leaderboard_labels(c, choice[q["category"] == c]))
           for c in CATS if (q["category"] == c).any()}
    out["F1 mean"] = float(np.mean(list(out.values())))
    return out


def by_threshold(q, s, threshold: dict) -> pd.Series:
    """a) when the score is above the question type's threshold, else the alternative."""
    rest = q["category"].map(entry.REST)
    return pd.Series(np.where(s > q["category"].map(threshold), 0, rest), index=q.index)


def rules(fit_q, eval_q, share_from: dict, reference: dict, pool=True, l2=entry.L2, feats=entry.FEATURES) -> pd.DataFrame:
    fitted = entry.fit(fit_q, feats, l2, pool)
    s = entry.score(fitted, eval_q)
    fit_share, true_share = entry.shares(fit_q), entry.shares(eval_q)
    majority = pd.Series([0 if true_share[c] > 0.5 else entry.REST[c] for c in eval_q["category"]], index=eval_q.index)
    rows = {"majority answer": f1s(eval_q, majority),
            "most likely (score > 0.5)": f1s(eval_q, by_threshold(eval_q, s, {c: 0.5 for c in CATS})),
            "balanced (score > share of a in the fit data)": f1s(eval_q, by_threshold(eval_q, s, fit_share))}
    for name, share in share_from.items():
        rows[f"share of a from {name}"] = f1s(eval_q, entry.choose_by_share(eval_q, s, share))
    for name, ref in reference.items():
        rows[f"threshold from {name}"] = f1s(eval_q, entry.choose(eval_q, s, entry.thresholds(ref, entry.score(fitted, ref))))
    rows["share of a from the answers (not available live)"] = f1s(eval_q, entry.choose_by_share(eval_q, s, true_share))
    return pd.DataFrame(rows).T.round(1)


def bootstrap(q, a, b, stat, n=1000, seed=0):
    """Trial-level bootstrap of stat(q, b) - stat(q, a): median and 95% interval."""
    ids = q["nct_id"].to_numpy()
    where = {i: np.flatnonzero(ids == i) for i in np.unique(ids)}
    names, rng, diffs = list(where), np.random.default_rng(seed), []
    for _ in range(n):
        pick = np.concatenate([where[names[j]] for j in rng.integers(0, len(names), len(names))])
        part = q.iloc[pick].reset_index(drop=True)
        diffs.append(stat(part, b.iloc[pick].reset_index(drop=True)) - stat(part, a.iloc[pick].reset_index(drop=True)))
    low, mid, high = np.nanpercentile(diffs, [2.5, 50, 97.5])
    return f"{mid:+.3f} ({low:+.3f} to {high:+.3f})"


def mean_auc(q, s) -> float:
    return float(np.nanmean(list(aucs(q, s).values())))


def compare(title, eval_q, variants: dict, reference, base: str) -> None:
    """Scores per variant on one evaluation set, and each variant's change in mean AUC against `base`.

    Choices use the entry's rule: thresholds from `reference`, scored by the same fit.
    """
    print(f"\n-- {title}")
    rows, scores = [], {}
    for name, (fit_q, feats, weights) in variants.items():
        fitted = entry.fit(fit_q, feats, weights=weights)
        scores[name] = entry.score(fitted, eval_q)
        threshold = entry.thresholds(reference, entry.score(fitted, reference))
        rows.append({"variant": name, **aucs(eval_q, scores[name]), **f1s(eval_q, entry.choose(eval_q, scores[name], threshold))})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    for name in variants:
        if name != base:
            print(f"   mean AUC, {name} minus {base}: {bootstrap(eval_q, scores[base], scores[name], mean_auc)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ctopen", default="../CT_Open")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--final", action="store_true", help="also score Summer 2026 (once per finished model)")
    args = parser.parse_args()
    pd.set_option("display.width", 250)
    t = load_tables(args.ctopen, args.db, args.cache)
    train, winter, summer25 = t["train"], t["winter25"], t["summer25"]
    early, late = model.time_split(train, 0.2)
    F = entry.FEATURES

    print("== Answer a) share per question type")
    print(pd.DataFrame({k: entry.shares(v) for k, v in (("early training", early), ("held-out training", late),
                                                         ("Winter 2025", winter), ("Summer 2025", summer25))}).round(3))

    print("\n== 1. Decision rule. Fit early training, score held-out training")
    print(rules(early, late, {"early training": entry.shares(early)}, {"early training": early}).to_string())
    print("\n== 1. Decision rule. Fit all training, score Winter 2025")
    print(rules(train, winter, {"training": entry.shares(train), "Summer 2025": entry.shares(summer25)},
                {"training": train, "Summer 2025": summer25}).to_string())

    print("\n== 1. Three-way score: fitted on three-way questions alone, or together with superiority questions")
    for title, fit_q, eval_q, share in (("held-out training", early, late, entry.shares(early)),
                                        ("Winter 2025", train, winter, entry.shares(summer25))):
        three = eval_q[eval_q["category"] == entry.THREE_WAY]
        alone = entry.score(entry.fit(fit_q, F, pool_three_way=False), three)
        pooled = entry.score(entry.fit(fit_q, F, pool_three_way=True), three)
        y = three["answer_idx"].astype(int)
        print(f"{title} ({len(three)} questions, {three['nct_id'].nunique()} trials): "
              f"AUC alone {model.auc(alone, y == 0):.3f}, together {model.auc(pooled, y == 0):.3f}, "
              f"difference {bootstrap(three, alone, pooled, lambda q, s: model.auc(s, q['answer_idx'].astype(int) == 0))}; "
              f"F1 alone {f1(y, entry.quota(alone, share[entry.THREE_WAY], 2)):.1f}, "
              f"together {f1(y, entry.quota(pooled, share[entry.THREE_WAY], 2)):.1f}")

    print("\n== Penalty. Fit early training, score held-out training; fit all training, score Winter 2025")
    rows = []
    for l2 in (1.0, 3.0, 10.0, 30.0, 100.0):
        a = entry.score(entry.fit(early, F, l2), late)
        b = entry.score(entry.fit(train, F, l2), winter)
        rows.append({"l2": l2, **{f"held-out {k}": v for k, v in aucs(late, a).items()},
                     **{f"Winter {k}": v for k, v in aucs(winter, b).items()}})
    print(pd.DataFrame(rows).round(3).to_string(index=False))

    print("\n== 3a. Without the industry-sponsor feature")
    no_industry = [f for f in F if f != "r_industry"]
    compare("Fit early training, score held-out training", late,
            {"all features": (early, F, None), "without industry": (early, no_industry, None)},
            early, "all features")
    compare("Fit all training, score Winter 2025 (thresholds from Summer 2025)", winter,
            {"all features": (train, F, None), "without industry": (train, no_industry, None)},
            summer25, "all features")

    print("\n== 3b. Adding live-style rounds to the training data")
    def stacked(*tables, weight=1.0):
        both = pd.concat(tables, ignore_index=True)
        w = pd.Series(np.where(np.arange(len(both)) < len(tables[0]), 1.0, weight), index=both.index)
        return both, F, w
    compare("Score Winter 2025 (thresholds from Summer 2025)", winter,
            {"training": (train, F, None),
             "training + Summer 2025": stacked(train, summer25),
             "training + Summer 2025, counted 5 times": stacked(train, summer25, weight=5.0),
             "Summer 2025 alone": (summer25, F, None)},
            summer25, "training")
    compare("Score held-out training (thresholds from early training)", late,
            {"early training": (early, F, None),
             "early training + Winter 2025 + Summer 2025": stacked(early, winter, summer25)},
            early, "early training")

    if args.final:
        summer26 = t["summer26"]()
        print("\n== Final check, once: Summer 2026. Thresholds from Winter 2025 + Summer 2025.")
        reference = pd.concat([winter, summer25], ignore_index=True)
        print("share of a) in the reference rounds:", {k: round(v, 3) for k, v in entry.shares(reference).items()},
              "| in Summer 2026:", {k: round(v, 3) for k, v in entry.shares(summer26).items()})
        # One model only: the entry's, fitted without Summer 2026.
        for name, (fit_q, feats, weights) in {"fit on training + Winter 2025 + Summer 2025": stacked(train, winter, summer25)}.items():
            fitted = entry.fit(fit_q, feats, weights=weights)
            s = entry.score(fitted, summer26)
            choice = entry.choose(summer26, s, entry.thresholds(reference, entry.score(fitted, reference)))
            scored = ctopen.score_choices(summer26.assign(choice_idx=choice))
            print(name, {**{k: round(v, 3) for k, v in aucs(summer26, s).items()},
                         **{k: round(v, 1) for k, v in f1s(summer26, choice).items()},
                         "balanced accuracy mean": round(100 * scored["overall"]["Balanced_Accuracy"], 1)})
        majority = pd.Series([0 if entry.shares(summer26)[c] > 0.5 else entry.REST[c] for c in summer26["category"]],
                             index=summer26.index)
        print("majority answer", {k: round(v, 1) for k, v in f1s(summer26, majority).items()})


if __name__ == "__main__":
    main()
