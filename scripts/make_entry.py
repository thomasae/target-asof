"""Make a CT Open entry for any round: features, fit, base-rate shift, prediction file.

The same command serves a past benchmark (answers present, so it is scored)
and a live round (no answers, so it only writes the entry).

    # Past round, as a check. Base rates from the round before it.
    python scripts/make_entry.py --questions ../CT_Open/datasets/Summer_2025.pickle \\
        --base-rate-from ../CT_Open/datasets/Winter_2025.pickle

    # Live round. Use the newest round with public answers for base rates.
    python scripts/make_entry.py --questions path/to/Winter_2026_questions.pickle \\
        --base-rate-from ../CT_Open/datasets/Summer_2025.pickle --name winter-2026

Writes, under entries/<name>/:
    entry.json           for a live round (.json questions): the file to upload
    predictions.pickle   for an older benchmark (.pickle): the old prediction format
    predictions.csv      the same, readable, with the features behind each row
    manifest.json        what was run, on which files, so the entry can be rebuilt

Trials not yet in the feature cache need the store (--db). The cache file is
updated, so later runs for the same round do not.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from target_asof import ctopen, features, model

GROUPS = {"support": model.SUPPORT, "phase": model.PHASE,
          "comparator": model.COMPARATOR, "age": ["era_NCT04", "era_NCT05+"]}
DEFAULT_TRAIN = ["Train_2025_part1.pickle", "Train_2025_part2.pickle", "Train_2025_part3.pickle"]


def sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:16]


def reason(row: dict, shifted_from: str | None) -> str:
    parts = [f"genetic support at trial start: {row['support']}", f"phase: {row['phase']}",
             f"registered: {model.era(row['nct_id'])}"]
    text = "Logistic model. Trial: " + "; ".join(parts) + "."
    return text + (f" Base rates from {shifted_from}." if shifted_from else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", required=True, help="the round's question file (pickle)")
    parser.add_argument("--train", nargs="*", help="training files (default: the three 2025 parts next to --ctopen)")
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--base-rate-from", help="a completed round with answers, for answer frequencies")
    parser.add_argument("--features", default="support,age", help="comma list from: " + ", ".join(GROUPS))
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--name", help="folder name under entries/ (default: the question file's name)")
    parser.add_argument("--out", default="entries")
    parser.add_argument("--rule", default="balanced", choices=["balanced", "most likely"],
                        help="how a confidence row becomes one answer (see model.choose)")
    args = parser.parse_args()

    train_files = args.train or [str(Path(args.ctopen) / f) for f in DEFAULT_TRAIN]
    feats = [f for group in args.features.split(",") if group.strip() for f in GROUPS[group.strip()]]

    live = args.questions.lower().endswith(".json")  # ct-open.net format, from 2026
    train = features.build(ctopen.load(*train_files), args.db, args.cache)
    if live:
        round_bench = None
        q = features.build_live(ctopen.load_live(args.questions), args.db, args.cache)
    else:
        round_bench = ctopen.load(args.questions)
        q = features.build(round_bench, args.db, args.cache)
    overlap = set(q["nct_id"]) & set(train["nct_id"])
    if overlap:
        raise SystemExit(f"{len(overlap)} trials are in both the training files and the round. Remove them first.")

    fitted = model.fit(train, features=feats, l2=args.l2)
    if args.base_rate_from:
        previous = ctopen.questions(ctopen.load(args.base_rate_from))
        q["confidences"] = model.predict(fitted, q, model.answer_frequencies(train),
                                         model.answer_frequencies(previous))
    else:
        q["confidences"] = model.predict(fitted, q)
    label = Path(args.base_rate_from).stem if args.base_rate_from else None
    q["reason"] = [reason(r, label) for r in q.to_dict("records")]

    name = args.name or Path(args.questions).stem.lower()
    folder = Path(args.out) / name
    folder.mkdir(parents=True, exist_ok=True)
    # Hard choices: what a live entry consists of. The rule compares each
    # confidence with the base rate the confidences were made for.
    rates = model.answer_frequencies(previous if args.base_rate_from else train)
    q["choice_idx"] = [model.choose(c, rates[cat], args.rule) for c, cat in zip(q["confidences"], q["category"])]
    if live:
        ctopen.write_choices(q, folder / "entry.json")
    else:
        predictions = ctopen.predictions_from_frame(q)
        ctopen.write_predictions(predictions, folder / "predictions.pickle")
    q.drop(columns=["answer_idx", "reason"]).to_csv(folder / "predictions.csv", index=False)

    manifest = {
        "made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "questions": {"file": args.questions, "sha256_16": sha256(args.questions),
                      "n_questions": len(q), "n_trials": int(q["nct_id"].nunique())},
        "train": [{"file": f, "sha256_16": sha256(f)} for f in train_files],
        "base_rate_from": args.base_rate_from,
        "features": feats, "l2": args.l2, "feature_cache": args.cache,
        "coverage": {"support": q.drop_duplicates("nct_id")["support"].value_counts().to_dict(),
                     "phase": q.drop_duplicates("nct_id")["phase"].value_counts().to_dict()},
    }
    manifest["rule"] = args.rule
    manifest["choices"] = {cat: g["choice_idx"].map(lambda i: "abc"[i]).value_counts().to_dict()
                           for cat, g in q.groupby("category")}
    has_answers = q["answer_idx"].notna().all()
    if has_answers:
        manifest["scores"] = ctopen.score(predictions, round_bench)
        manifest["choice_scores"] = ctopen.score_choices(q)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=float) + "\n")

    print(f"{len(q)} questions on {q['nct_id'].nunique()} trials -> {folder}/")
    print("coverage:", manifest["coverage"])
    print("choices:", manifest["choices"])
    if has_answers:
        print("choice scores:", {c: {k: round(v, 4) for k, v in v.items()} for c, v in manifest["choice_scores"].items()})
    if has_answers:
        for cat, s in manifest["scores"].items():
            print(cat, {k: round(v, 4) for k, v in s.items()})
    else:
        print("No answers in the question file, so nothing was scored.")


if __name__ == "__main__":
    main()
