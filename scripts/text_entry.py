"""Build a live entry with the text features, from exported tables. Needs scikit-learn.

    python scripts/export_tables.py                  # where the store is
    python scripts/text_entry.py --check             # Summer 2026, once per finished model
    python scripts/text_entry.py --name winter-2027  # writes entries/winter-2027/

Model: `target_asof.entry` on its 31 features plus the four text columns of
`target_asof.textfeat`. Fitted on training + Winter 2025 + Summer 2025 +
Summer 2026 (for --check: without Summer 2026). Answer a) when the score is
above the share of a) answers in the fitting data; for three-way questions,
above 0.5 (--three-way-cut). Nothing is uploaded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

import entry_checks as ec
import text_check as tc
from target_asof import ctopen, entry, regfeat, textfeat


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tables", default="data/derived")
    parser.add_argument("--round", default="winter27", help="the live round's name in the exported tables")
    parser.add_argument("--name", default="winter-2027")
    parser.add_argument("--out", default="entries")
    parser.add_argument("--three-way-cut", type=float, default=0.5, help="score above which a three-way question gets a)")
    parser.add_argument("--check", action="store_true", help="score Summer 2026 instead of building the entry")
    parser.add_argument("--save", action="store_true", help="with --check: also write the Summer 2026 scores to "
                        "entries/check-summer-2026-text/ (question ids s26-<n>), for scripts/agent_check.py")
    parser.add_argument("--without-genetics", action="store_true",
                        help="leave out the genetic-support features: the twin entry for the planned comparison")
    args = parser.parse_args()
    features = [f for f in textfeat.FEATURES if not (args.without_genetics and f in regfeat.GENETICS)]
    t = tc.load(args.tables)
    past = ["train", "winter25", "summer25"] + ([] if args.check else ["summer26"])
    fit_q = pd.concat([t[k] for k in past], ignore_index=True)
    target = (t["summer26"] if args.check else t[args.round]).reset_index(drop=True)
    if set(target["nct_id"]) & set(fit_q["nct_id"]):
        raise SystemExit("Trials of the round are also in the fitting data.")
    fit_t, others = textfeat.add(fit_q, {"round": target})
    q = others["round"]
    fitted = entry.fit(fit_t, features)
    threshold = entry.shares(fit_t)
    # Three-way questions: a stricter cut. Significant differences are rare in live rounds (3 to 15% of
    # three-way answers), so the base-rate cut answers "difference" far too often for macro-F1. With the
    # text model, 0.5 was at least as good on both checking sets (docs/RESULTS.md, 2026-11-24).
    threshold[entry.THREE_WAY] = args.three_way_cut
    q["score_a"] = entry.score(fitted, q)
    q["choice_idx"] = entry.choose(q, q["score_a"], threshold)
    choices = {cat: g["choice_idx"].map(lambda i: "abc"[i]).value_counts().to_dict() for cat, g in q.groupby("category")}
    print(f"fitted on {len(fit_t)} questions from {fit_t['nct_id'].nunique()} trials; {len(features)} features")
    print("thresholds:", {k: round(v, 3) for k, v in threshold.items()})
    print("choices:", choices)

    if args.check:
        scored = ctopen.score_choices(q)
        print("Summer 2026:", {k: round(v, 3) for k, v in ec.aucs(q, q["score_a"]).items()})
        for cat, s in scored.items():
            print(f"  {cat}: " + ", ".join(f"{k} {100 * v:.1f}" if k != "n" else f"n {v}" for k, v in s.items()))
        if args.save:
            folder = Path(args.out) / "check-summer-2026-text"
            folder.mkdir(parents=True, exist_ok=True)
            q["question_id"] = [f"s26-{n}" for n in range(len(q))]      # the order of the Summer 2026 file
            q[["question_id", "nct_id", "category", "score_a", "choice_idx", "answer_idx"]].to_csv(
                folder / "predictions.csv", index=False)
            (folder / "manifest.json").write_text(json.dumps(
                {"round": "summer26", "fit": {"rounds": past}, "thresholds": threshold,
                 "note": "Check only, not an entry. Fitted without Summer 2026."}, indent=2, default=float) + "\n")
            print(f"saved to {folder}")
        return

    folder = Path(args.out) / args.name
    folder.mkdir(parents=True, exist_ok=True)
    written = ctopen.write_choices(q, folder / "entry.json")
    keep = ["question_id", "nct_id", "category", "score_a", "choice_idx"] + features
    q[keep].to_csv(folder / "predictions.csv", index=False)
    weights = {cat: dict(zip(["intercept"] + features + (["is_three_way"] if cat == entry.THREE_WAY else []),
                             [round(float(w), 4) for w in W[:, 1]])) for cat, W in fitted["weights"].items()}
    manifest = {
        "made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "model": ("registry + question + text, genetics left out" if args.without_genetics else
                  "registry + question + genetics + text") + " (target_asof.entry, target_asof.textfeat)",
        "built_with": "scripts/text_entry.py from the tables of scripts/export_tables.py",
        "tables": {name: sha(f"{args.tables}/{name}") for name in
                   ("entry_tables.csv.gz", "question_text.csv.gz", "trial_text.csv.gz")},
        "questions": {"round": args.round, "n_questions": len(q), "n_trials": int(q["nct_id"].nunique())},
        "fit": {"rounds": past, "n_questions": len(fit_t), "n_trials": int(fit_t["nct_id"].nunique())},
        "features": features, "l2": entry.L2, "pool_three_way": True,
        "rule": "a) when the score is above the share of a) in the fitting data; three-way questions: above --three-way-cut",
        "thresholds": threshold, "choices": choices, "weights": weights,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=float) + "\n")
    print(f"{len(written)} answers -> {folder}/entry.json. Nothing was uploaded.")


if __name__ == "__main__":
    main()
