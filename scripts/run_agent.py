"""The language-model step for a live round. Run on your own machine: it needs the internet and an API key.

    export ANTHROPIC_API_KEY=...            # never put the key in a file of this repository

    # 1. See what would be sent, and how much text it is. Calls nothing.
    python scripts/run_agent.py --limit 100 --dry-run

    # 2. Pilot: 100 trials, one call each (trials with many questions take two or more).
    python scripts/run_agent.py --limit 100

    # 3. Read entries/winter-2027-agent/replies.jsonl, then build an entry that uses the replies.
    python scripts/run_agent.py --build

One call per trial covers all of its questions (target_asof.trialagent), with
up to five similar past trials and their results in the prompt. No web search. Replies are appended to replies.jsonl as they arrive, so the run
can be stopped and continued, and --limit can be raised later without
repeating calls. --build moves the fitted model's score part of the way
toward the language model's (capped) and applies the same thresholds as the
text entry. Questions without a reply keep the text entry's answer. Nothing
is uploaded.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
from pathlib import Path

from target_asof import ctopen, llm, trialagent

RATES = {"Endpoint": 0.77, "Superiority": 0.60, "ComparativeEffect": 0.06}   # share of a) in the three past live-style rounds


SIZE_BANDS = (3, 6, 12, 25)


def load_round(args):
    live = ctopen.load_live(args.questions)
    with open(args.auxiliary, encoding="utf-8") as handle:
        aux = {str(k).upper(): v for k, v in json.load(handle).items()}
    by_trial = collections.defaultdict(list)
    for qid, item in live.items():
        measure = item.get("outcome_measure") if isinstance(item.get("outcome_measure"), dict) else {}
        by_trial[str(item["nctid"]).upper()].append({
            "question_id": str(qid), "category": ctopen.LIVE_CATEGORY[str(item["question_type"]).lower()],
            "measure": measure.get("measure"), "time_frame": measure.get("timeFrame"),
            "arms": [a.get("label") for a in item.get("arms_info") or [] if isinstance(a, dict)],
            "options": item["question_options"]})
    similar = {}
    if args.similar and Path(args.similar).exists():
        similar = json.loads(Path(args.similar).read_text(encoding="utf-8"))
    else:
        print(f"note: no similar-trials file at {args.similar}; prompts will say 'None found'")
    return aux, by_trial, similar


def pick_trials(aux, by_trial, args) -> list[str]:
    ids = sorted(by_trial)
    if args.select == "completed":
        def done(n):
            status = aux[n]["protocolSection"].get("statusModule", {})
            return status.get("overallStatus") == "COMPLETED" or (status.get("primaryCompletionDateStruct") or {}).get("type") == "ACTUAL"
        ids = [n for n in ids if done(n)]
    random.Random(args.seed).shuffle(ids)       # the same order every time, so a larger --limit extends a smaller one
    if args.select == "likely":                 # stable sort: the shuffle breaks ties
        ids.sort(key=lambda n: -trialagent.readout_weight(aux[n], args.deadline))
    return ids[:args.limit] if args.limit else ids


def kind_rates(tables: str, rounds: list[str]) -> dict:
    """Share of a) per kind of trial (trialagent.trial_kind) and question type, in past rounds with answers."""
    import pandas as pd
    t = pd.read_csv(tables, usecols=["round", "category", "answer_idx", "r_industry", "r_phase3"])
    t = t[t["round"].isin(rounds)]
    kind = t["r_industry"].map({1: "industry-sponsored", 0: "not industry-sponsored"}) \
        + t["r_phase3"].map({1: ", phase 3", 0: ", earlier than phase 3"})
    share = (t["answer_idx"] == 0).groupby([kind, t["category"]]).mean()
    return {k: {cat: round(float(v), 2) for cat, v in share[k].items()} for k in share.index.levels[0]}


def chunks(questions):
    n = trialagent.MAX_QUESTIONS
    return [questions[i:i + n] for i in range(0, len(questions), n)]


def read_replies(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def run(args) -> None:
    aux, by_trial, similar = load_round(args)
    rates = json.loads(Path(args.rates).read_text()) if args.rates else RATES
    by_kind = kind_rates(args.tables, args.kind_rounds) if args.kind_rates else {}
    if by_kind:
        print("answer rates shown per kind of trial:", json.dumps(by_kind, indent=1))
    kind = lambda n: trialagent.trial_kind(aux[n])
    make = lambda n, part: trialagent.prompt(trialagent.trial_summary(aux[n]), part, rates, similar.get(n),
                                             kind(n) if by_kind else None, by_kind.get(kind(n)))
    trials = pick_trials(aux, by_trial, args)
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "replies.jsonl"
    done = {(r["nct_id"], r["chunk"], r["run"]) for r in read_replies(path)}
    jobs = [(n, c, r, part) for n in trials for c, part in enumerate(chunks(by_trial[n])) for r in range(args.runs)
            if (n, c, r) not in done]
    chars = sum(len(make(n, part)) for n, _, _, part in jobs)
    print(f"{len(trials)} trials selected ({args.select}), {sum(len(by_trial[n]) for n in trials)} questions; "
          f"{len(jobs)} calls to make, {len(done)} already saved")
    if args.select == "likely":
        total = sum(trialagent.readout_weight(aux[n], args.deadline) for n in by_trial)
        share = sum(trialagent.readout_weight(aux[n], args.deadline) for n in trials) / total
        print(f"these {len(trials)} of {len(by_trial)} trials carry about {100 * share:.0f}% of the expected scored trials "
              f"(rough: from the kinds of trial scored in past rounds)")
    print(f"prompt text: {chars:,} characters, roughly {chars // 4:,} input tokens; "
          f"replies up to {args.max_tokens} tokens each, typically a few hundred")
    if args.dry_run:
        if jobs:
            n, _, _, part = jobs[0]
            print("\n--- first prompt ---\n" + make(n, part))
        return
    if args.max_calls and len(jobs) > args.max_calls:
        print(f"stopping after --max-calls {args.max_calls}")
        jobs = jobs[:args.max_calls]
    ask = llm.anthropic(args.model, max_tokens=args.max_tokens)
    used = collections.Counter()
    with open(path, "a", encoding="utf-8") as handle:
        for i, (n, c, r, part) in enumerate(jobs, 1):
            text, usage = ask(make(n, part))
            parsed = trialagent.parse_reply(text, len(part))
            handle.write(json.dumps({"nct_id": n, "chunk": c, "run": r, "model": args.model, "kind_rates": bool(by_kind),
                                     "question_ids": [q["question_id"] for q in part],
                                     "parsed": parsed, "reply": text, "usage": usage}) + "\n")
            handle.flush()
            used.update({"input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
                         "unusable": parsed is None})
            if i % 10 == 0 or i == len(jobs):
                print(f"  {i} / {len(jobs)}  tokens in {used['input_tokens']:,} out {used['output_tokens']:,}  "
                      f"unusable replies {used['unusable']}")
    print(f"saved to {path}. Multiply the token counts by your model's prices for the cost.")


def build(args) -> None:
    folder = Path(args.out)
    replies = []
    for r in read_replies(folder / "replies.jsonl"):
        if not r.get("parsed"):                      # parse again: the parser may have improved since the run
            r["parsed"] = trialagent.parse_reply(r.get("reply") or "", len(r["question_ids"]))
        if r["parsed"]:
            replies.append(r)
    if not replies:
        raise SystemExit(f"No usable replies in {folder / 'replies.jsonl'}. Run without --build first.")
    llm_scores = collections.defaultdict(list)
    flagged = set()
    for r in replies:
        if r["parsed"]["knows_result"]:
            flagged.add(r["nct_id"])
        for qid, p in zip(r["question_ids"], r["parsed"]["p_a"]):
            llm_scores[qid].append(p)
    thresholds = json.loads(Path(args.manifest).read_text())["thresholds"]
    rest = {"Endpoint": 1, "Superiority": 1, "ComparativeEffect": 2}
    rows, changed, moved = [], collections.Counter(), collections.Counter()
    halted = set()
    if args.registry_now:        # trials stopped since the question file was made: see scripts/registry_now.py
        import registry_now
        halted = registry_now.stopped(json.loads(Path(args.registry_now).read_text(encoding="utf-8")))
    overruled, base_choice = collections.Counter(), []
    with open(args.predictions, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            cat, base = row["category"], float(row["score_a"])
            runs = [] if cat in args.text_only else llm_scores.get(row["question_id"], [])
            score = trialagent.combine(base, runs, args.weight, args.max_shift)
            choice = 0 if score > thresholds[cat] else rest[cat]
            if row["nct_id"].upper() in halted and choice == 0:
                choice = rest[cat]
                overruled[cat] += 1
            moved[cat] += bool(runs)
            changed[cat] += choice != int(row["choice_idx"])
            base_choice.append(int(row["choice_idx"]))
            rows.append({"question_id": row["question_id"], "nct_id": row["nct_id"], "category": cat,
                         "score_model": round(base, 4), "score_combined": round(score, 4),
                         "llm_runs": len(runs), "choice_idx": choice})
    tag = ""
    if args.keep_share:          # per question type and kind of trial, as many a) as the base entry; the model only reorders
        tag = "-keep-share"
        with open(args.auxiliary, encoding="utf-8") as handle:
            aux = {str(k).upper(): v for k, v in json.load(handle).items()}
        part = [i for i, r in enumerate(rows) if r["category"] not in args.text_only and rest[r["category"]] == 1]
        size = collections.Counter(r["nct_id"] for r in rows)       # questions the trial has in the round
        band = lambda n: sum(size[n] > edge for edge in SIZE_BANDS) if args.keep_share_by_size else 0
        if args.keep_share_by_size:
            tag += "-size"
        picked = trialagent.keep_share([(rows[i]["category"], trialagent.trial_kind(aux[rows[i]["nct_id"].upper()]),
                                         band(rows[i]["nct_id"])) for i in part],
                                       [base_choice[i] == 0 for i in part], [rows[i]["score_combined"] for i in part])
        changed, overruled = collections.Counter(), collections.Counter()
        for i, is_a in zip(part, picked):
            rows[i]["choice_idx"] = 0 if is_a else 1
        for i, r in enumerate(rows):
            if r["nct_id"].upper() in halted and r["choice_idx"] == 0:
                r["choice_idx"] = rest[r["category"]]
                overruled[r["category"]] += 1
            changed[r["category"]] += r["choice_idx"] != base_choice[i]
    entry = {r["question_id"]: [ctopen.LETTERS[r["choice_idx"]]] for r in rows}
    (folder / f"entry{tag}.json").write_text(json.dumps(entry))
    with open(folder / f"predictions{tag}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tokens = collections.Counter()
    for r in read_replies(folder / "replies.jsonl"):
        tokens.update({k: r["usage"].get(k, 0) for k in ("input_tokens", "output_tokens")})
    manifest = {"base_entry": args.predictions, "keep_share": args.keep_share, "keep_share_by_size": args.keep_share_by_size, "thresholds": thresholds, "weight": args.weight, "max_shift": args.max_shift,
                "stopped_trials": len(halted), "answers_set_to_not_a_for_stopped_trials": dict(overruled),
                "question_types_left_to_the_base_entry": args.text_only, "select": args.select, "limit": args.limit,
                "trials_with_replies": len({r["nct_id"] for r in replies}), "questions_with_replies": dict(moved),
                "answers_changed_from_base": dict(changed), "trials_where_the_model_said_it_knows_the_result": sorted(flagged),
                "models": sorted({r["model"] for r in replies}), "tokens": dict(tokens), "n_answers": len(entry)}
    (folder / f"manifest{tag}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "trials_where_the_model_said_it_knows_the_result"}, indent=2))
    print(f"trials where the model said it knows the result: {len(flagged)} (listed in manifest.json; read these first)")
    print(f"{len(entry)} answers -> {folder / f'entry{tag}.json'}. Nothing was uploaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", default="../CT_Open/live/winter_2027_questions.json")
    parser.add_argument("--auxiliary", default="../CT_Open/live/winter_2027_auxiliary.json")
    parser.add_argument("--predictions", default="entries/winter-2027-text/predictions.csv",
                        help="the entry to start from (needs question_id, category, score_a, choice_idx)")
    parser.add_argument("--manifest", default="entries/winter-2027-text/manifest.json", help="for its thresholds")
    parser.add_argument("--similar", default="data/derived/similar_trials_winter27.json",
                        help="similar past trials per trial (scripts/similar_trials.py)")
    parser.add_argument("--out", default="entries/winter-2027-agent")
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--select", default="completed", choices=["completed", "likely", "all"],
                        help="completed: trials whose primary completion has passed. likely: all trials, those of the "
                             "kind scored most often in past rounds first (trialagent.readout_weight), so --limit is a budget")
    parser.add_argument("--deadline", default="2026-12-01", help="the round's deadline, for --select likely")
    parser.add_argument("--limit", type=int, default=100, help="number of trials (0 = all selected)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--runs", type=int, default=1, help="calls per trial; several runs are averaged")
    parser.add_argument("--max-tokens", type=int, default=2500)
    parser.add_argument("--max-calls", type=int, help="stop after this many calls, as a spending guard")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--weight", type=float, default=0.5, help="how far to move toward the language model (0 to 1)")
    parser.add_argument("--max-shift", type=float, default=1.0, help="largest move, in log-odds")
    parser.add_argument("--text-only", nargs="*", default=[], metavar="TYPE",
                        help="with --build: question types that keep the base entry's answer, e.g. ComparativeEffect")
    parser.add_argument("--registry-now", help="with --build: today's registry status (scripts/registry_now.py); "
                        "questions of trials stopped since never get a)")
    parser.add_argument("--keep-share", action="store_true",
                        help="with --build: per question type and kind of trial, answer a) as often as the base entry; "
                             "the language model only changes which questions get it. Files get the suffix -keep-share")
    parser.add_argument("--keep-share-by-size", action="store_true",
                        help="--keep-share, also within bands of how many questions the trial has (up to 3, 6, 12, 25, "
                             "more): the language model gives lower chances to trials with many questions, and past "
                             "rounds show no such drop (docs/RESULTS.md, 2026-11-29)")
    parser.add_argument("--rates", help="JSON file of base rates for the prompt (default: the three past live rounds)")
    parser.add_argument("--kind-rates", action="store_true",
                        help="also show the model the answer rates of past trials of this trial's kind (sponsor and "
                             "phase). Replies go to their own folder, <out>-kind")
    parser.add_argument("--tables", default="data/derived/entry_tables.csv.gz", help="for --kind-rates")
    parser.add_argument("--check-round", action="store_true",
                        help="Summer 2026 instead of Winter 2027, all trials: see scripts/agent_check.py")
    args = parser.parse_args()
    if args.check_round:
        check = "data/derived/check_summer26"
        args.questions, args.auxiliary, args.rates = f"{check}/questions.json", f"{check}/auxiliary.json", f"{check}/rates.json"
        args.predictions = "entries/check-summer-2026-text/predictions.csv"
        args.manifest = "entries/check-summer-2026-text/manifest.json"
        args.similar = "data/derived/similar_trials_summer26.json"
        args.out, args.select, args.limit = "entries/check-summer-2026-agent", "all", 0
    args.keep_share = args.keep_share or args.keep_share_by_size
    args.kind_rounds = ["winter25", "summer25"] + ([] if args.check_round else ["summer26"])
    if args.kind_rates:
        args.out += "-kind"
    build(args) if args.build else run(args)


if __name__ == "__main__":
    main()
