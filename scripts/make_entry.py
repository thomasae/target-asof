"""Make a CT Open entry for any round: features, fit, choices, entry file.

The same command serves a past benchmark (answers present, so it is scored)
and a live round (no answers, so it only writes the entry). Nothing is
uploaded: the entry file is for review.

    # Live round, registry model (the default). Records come from the round's auxiliary file.
    python scripts/make_entry.py --questions ../CT_Open/live/winter_2027_questions.json \\
        --auxiliary ../CT_Open/live/winter_2027_auxiliary.json --name winter-2027 \\
        --extra-train ../CT_Open/datasets/Winter_2025.pickle ../CT_Open/datasets/Summer_2025.pickle \\
                      ../CT_Open/live/summer_2026_with_answers.pickle

Note, 2026-11-24: this script builds the first Winter 2027 entry
(entries/winter-2027/), with thresholds taken from live rounds. The later
entry with text features and the newer answer rule is built by
scripts/text_entry.py.

The registry model (`target_asof.entry`) uses registry, question and genetics
features. Rounds given with --extra-train are added to the training data and
set the answer thresholds (override with --thresholds-from). Records for
older rounds come from --registry-records (scripts/fetch_registry.py).

The earlier, simpler model (genetic support, trial age, base-rate shift) is
kept as --model simple; the 2026-11-22 and 2026-11-23 tables in
docs/RESULTS.md that name this script were made with it:

    # Past round, as a check. Base rates from the round before it.
    python scripts/make_entry.py --model simple --questions ../CT_Open/datasets/Summer_2025.pickle \\
        --base-rate-from ../CT_Open/datasets/Winter_2025.pickle

    # Live round. Use the newest round with public answers for base rates.
    python scripts/make_entry.py --model simple --questions path/to/Winter_2026_questions.pickle \\
        --base-rate-from ../CT_Open/datasets/Summer_2025.pickle --name winter-2026

Writes, under entries/<name>/:
    entry.json           for a live round (.json questions): the file to upload
    predictions.pickle   simple model, older benchmark (.pickle): the old prediction format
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

from target_asof import ctopen, entry, features, model, regfeat, registry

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


def registry_entry(args, train_files: list[str]) -> None:
    """The registry model: see `target_asof.entry`."""
    live = args.questions.lower().endswith(".json")
    old = regfeat.trial_table(registry.load(args.registry_records))

    def past(paths):
        bench = ctopen.load(*paths)
        missing = {k[0] for k in bench} - set(old["nct_id"])
        if missing:
            raise SystemExit(f"{len(missing)} trials in {paths} have no registry record in {args.registry_records}. "
                             "Run scripts/fetch_registry.py first.")
        return bench, features.build_registry(bench, old, args.db, args.cache)

    _, train = past(train_files)
    extra = {path: past([path])[1] for path in args.extra_train or []}
    reference_files = args.thresholds_from or list(extra)
    if not reference_files:
        raise SystemExit("Give completed rounds with --extra-train or --thresholds-from: they set the answer thresholds.")
    reference = pd.concat([extra[p] if p in extra else past([p])[1] for p in reference_files], ignore_index=True)
    fit_q = pd.concat([train, *extra.values()], ignore_index=True)

    round_bench = None
    if live:
        if not args.auxiliary:
            raise SystemExit("A live round needs its auxiliary file (--auxiliary) for the registry records.")
        with open(args.auxiliary, encoding="utf-8") as handle:
            records = {str(k).upper(): v for k, v in json.load(handle).items()}
        questions = ctopen.load_live(args.questions)
        wanted = {str(item["nctid"]).upper() for item in questions.values()}
        if wanted - set(records):
            raise SystemExit(f"{len(wanted - set(records))} trials of the round are not in {args.auxiliary}.")
        q = features.build_registry_live(questions, regfeat.trial_table({k: records[k] for k in sorted(wanted)}),
                                         args.db, args.cache)
    else:
        round_bench, q = past([args.questions])
    overlap = set(q["nct_id"]) & set(fit_q["nct_id"])
    if overlap:
        raise SystemExit(f"{len(overlap)} trials are in both the fitting data and the round. Remove them first.")

    feats = [f for f in entry.FEATURES if f not in set(args.drop or [])]
    unknown = set(args.drop or []) - set(entry.FEATURES)
    if unknown:
        raise SystemExit(f"--drop names features the model does not have: {sorted(unknown)}")
    l2 = entry.L2 if args.l2 is None else args.l2
    fitted = entry.fit(fit_q, feats, l2)
    threshold = entry.thresholds(reference, entry.score(fitted, reference))
    q["score_a"] = entry.score(fitted, q)
    q["choice_idx"] = entry.choose(q, q["score_a"], threshold)

    name = args.name or Path(args.questions).stem.lower()
    folder = Path(args.out) / name
    folder.mkdir(parents=True, exist_ok=True)
    if live:
        written = ctopen.write_choices(q, folder / "entry.json")
        if set(written) != {str(k) for k in questions}:
            raise SystemExit("The entry does not cover exactly the round's question ids. Nothing should be uploaded.")
    keep = ["question_id"] if live else ["endpoint", "question_idx"]
    keep += ["nct_id", "category", "measure", "score_a", "choice_idx", "support", "phase"] + feats
    q[keep].to_csv(folder / "predictions.csv", index=False)

    per_trial = q.drop_duplicates("nct_id")
    structured = [f for f in feats if f.startswith(("r_", "g_"))]
    choices = {cat: g["choice_idx"].map(lambda i: "abc"[i]).value_counts().to_dict() for cat, g in q.groupby("category")}
    manifest = {
        "made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "model": "registry (target_asof.entry)",
        "questions": {"file": args.questions, "sha256_16": sha256(args.questions),
                      "n_questions": len(q), "n_trials": int(q["nct_id"].nunique())},
        "auxiliary": {"file": args.auxiliary, "sha256_16": sha256(args.auxiliary)} if live else None,
        "train": [{"file": f, "sha256_16": sha256(f)} for f in train_files + list(extra)],
        "thresholds_from": reference_files,
        "share_of_a_in_those_rounds": entry.shares(reference),
        "thresholds": threshold,
        "features": feats, "l2": l2, "pool_three_way": True, "feature_cache": args.cache,
        "fit": {"n_questions": len(fit_q), "n_trials": int(fit_q["nct_id"].nunique())},
        "coverage": {"support": per_trial["support"].value_counts().to_dict()},
        "trial_feature_means": {"fit data": fit_q.drop_duplicates("nct_id")[structured].mean().round(3).to_dict(),
                                "this round": per_trial[structured].mean().round(3).to_dict()},
        "choices": choices,
    }
    has_answers = bool(q["answer_idx"].notna().all())
    if has_answers:
        manifest["choice_scores"] = ctopen.score_choices(q)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=float) + "\n")

    print(f"{len(q)} questions on {q['nct_id'].nunique()} trials -> {folder}/")
    print(f"fitted on {len(fit_q)} questions from {fit_q['nct_id'].nunique()} trials, l2 = {l2}, {len(feats)} features")
    print("thresholds:", {k: round(v, 3) for k, v in threshold.items()},
          "| share of a) in the reference rounds:", {k: round(v, 3) for k, v in entry.shares(reference).items()})
    print("choices:", choices)
    if has_answers:
        print("choice scores:", {c: {k: round(float(v), 4) for k, v in s.items()}
                                 for c, s in manifest["choice_scores"].items()})
    else:
        print("No answers in the question file, so nothing was scored. Nothing was uploaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", required=True, help="the round's question file (.pickle, or .json for a live round)")
    parser.add_argument("--train", nargs="*", help="training files (default: the three 2025 parts next to --ctopen)")
    parser.add_argument("--ctopen", default="../CT_Open/datasets")
    parser.add_argument("--base-rate-from", help="simple model: a completed round with answers, for answer frequencies")
    parser.add_argument("--model", default="registry", choices=["registry", "simple"])
    parser.add_argument("--auxiliary", help="registry model, live round: the round's auxiliary file (registry records)")
    parser.add_argument("--registry-records", default="../CT_Open/live/registry_records.jsonl",
                        help="registry model: records for older rounds (scripts/fetch_registry.py)")
    parser.add_argument("--extra-train", nargs="*", help="registry model: completed rounds added to the training data")
    parser.add_argument("--thresholds-from", nargs="*",
                        help="registry model: completed rounds that set the answer thresholds (default: --extra-train)")
    parser.add_argument("--drop", nargs="*", help="registry model: features to leave out, for example r_industry")
    parser.add_argument("--features", default="support,age", help="simple model: comma list from: " + ", ".join(GROUPS))
    parser.add_argument("--l2", type=float, help="L2 penalty (default: 10 for the registry model, 1 for the simple one)")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--name", help="folder name under entries/ (default: the question file's name)")
    parser.add_argument("--out", default="entries")
    parser.add_argument("--rule", default="balanced", choices=["balanced", "most likely"],
                        help="simple model: how a confidence row becomes one answer (see model.choose)")
    args = parser.parse_args()

    train_files = args.train or [str(Path(args.ctopen) / f) for f in DEFAULT_TRAIN]
    if args.model == "registry":
        registry_entry(args, train_files)
        return
    args.l2 = 1.0 if args.l2 is None else args.l2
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
