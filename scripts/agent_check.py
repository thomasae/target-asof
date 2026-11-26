"""Run the language-model step on Summer 2026, a round with known answers, and score it against the text entry.

A one-sided check. Summer 2026 results are public, and the model may have seen some of them in training, so a
good score here proves nothing. A score below the text entry's, despite that advantage, is a reason not to use
the language-model step in the live round.

    python scripts/agent_check.py prepare        # questions without answers, registered plans, prompt base rates
    python scripts/text_entry.py --check --save  # the text model's scores, fitted without Summer 2026
    python scripts/similar_trials.py --round summer26
    python scripts/run_agent.py --check-round --dry-run       # then without --dry-run, then --build
    python scripts/agent_check.py score

Question ids are "s26-<n>", n being the question's position in the Summer 2026 file (the same order as the
exported tables). Nothing here is an entry for upload.
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

import pandas as pd

from target_asof import ctopen

SUMMER = "../CT_Open/live/summer_2026_with_answers.pickle"
FOLDER = Path("data/derived/check_summer26")
TYPE = {"Endpoint": "endpoint", "Superiority": "superiority", "ComparativeEffect": "non-inferiority"}


def question_id(n: int) -> str:
    return f"s26-{n}"


def live_items(benchmark: dict) -> dict:
    """The round in the live round's question format, answers left out. Same order as `ctopen.questions`."""
    items, n = {}, 0
    for (nct_id, endpoint), item in benchmark.items():
        try:
            measure = ast.literal_eval(endpoint)
        except (ValueError, SyntaxError):
            measure = {"measure": endpoint}
        measure = {("outcomeType" if k == "outcome_type" else k): v for k, v in measure.items()}
        for options in item["question_list_of_lists"]:
            items[question_id(n)] = {
                "nctid": nct_id, "outcome_measure": measure,
                "question_options": [f"{ctopen.LETTERS[i]}) {text}" for i, text in enumerate(options)],
                "question_type": TYPE[ctopen.category(item["meta_label"], len(options))],
                "arms_info": item.get("arms") or []}
            n += 1
    return items


def registered_plans(path: str, nct_ids: set[str]) -> dict:
    """Registry records of these trials, the protocol section only: no results, no other sections."""
    plans = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["nct_id"].upper() in nct_ids:
                plans[row["nct_id"].upper()] = {"protocolSection": row["record"].get("protocolSection", {})}
    return plans


def prepare(args) -> None:
    benchmark = ctopen.load(args.summer)
    items = live_items(benchmark)
    q = ctopen.questions(benchmark)
    assert len(q) == len(items)
    nct_ids = {str(v["nctid"]).upper() for v in items.values()}
    plans = registered_plans(args.registry, nct_ids)
    tables = pd.read_csv(f"{args.tables}/entry_tables.csv.gz", usecols=["round", "category", "answer_idx"])
    earlier = tables[tables["round"].isin(["winter25", "summer25"])]
    rates = {cat: round(float((g["answer_idx"] == 0).mean()), 2) for cat, g in earlier.groupby("category")}
    out = Path(args.folder)
    out.mkdir(parents=True, exist_ok=True)
    (out / "questions.json").write_text(json.dumps(items))
    (out / "auxiliary.json").write_text(json.dumps(plans))
    (out / "rates.json").write_text(json.dumps(rates))
    print(f"{len(items)} questions, {len(nct_ids)} trials ({len(plans)} with a registry record) -> {out}")
    print("base rates shown in the prompt (Winter 2025 + Summer 2025 only):", rates)


def score(args) -> None:
    truth = ctopen.questions(ctopen.load(args.summer))
    truth["question_id"] = [question_id(n) for n in range(len(truth))]
    truth = truth.set_index("question_id")[["answer_idx"]]
    text = pd.read_csv(args.text, dtype={"question_id": str}).set_index("question_id")
    agent = pd.read_csv(args.agent, dtype={"question_id": str}).set_index("question_id")
    covered = agent.index[agent["llm_runs"] > 0]
    both = text[["nct_id", "category", "choice_idx"]].join(truth).join(
        agent[["choice_idx", "score_combined"]].rename(columns={"choice_idx": "choice_idx_agent"}))
    print(f"{len(covered)} of {len(both)} questions have a language-model reply "
          f"({both.loc[covered, 'nct_id'].nunique()} of {both['nct_id'].nunique()} trials)\n")
    for label, part in (("All Summer 2026 questions", both), ("Only questions with a reply", both.loc[covered])):
        print(label)
        print(f"  {'':18s} {'text entry':>22s} {'agent entry':>22s}   (macro-F1 / balanced accuracy x 100)")
        a, b = ctopen.score_choices(part, "choice_idx"), ctopen.score_choices(part, "choice_idx_agent")
        for cat in [c for c in a if c != "overall"] + ["overall"]:
            n = a[cat].get("n", "")
            show = lambda s: f"{100 * s['Macro-F1']:5.1f} / {100 * s['Balanced_Accuracy']:5.1f}"
            print(f"  {cat:18s} {show(a[cat]):>22s} {show(b[cat]):>22s}   {f'n {n}' if n else ''}")
        changed = part[part["choice_idx"] != part["choice_idx_agent"]]
        right = lambda col: sum(int(t == c) for cat, g in changed.groupby("category")
                                for t, c in zip(ctopen.leaderboard_labels(cat, g["answer_idx"]), ctopen.leaderboard_labels(cat, g[col])))
        print(f"  answers changed: {len(changed)}; right before {right('choice_idx')}, right after {right('choice_idx_agent')}")
        share = lambda col: part.groupby("category")[col].apply(lambda s: round(float((s == 0).mean()), 2)).to_dict()
        print(f"  share of a): truth {share('answer_idx')}, text {share('choice_idx')}, agent {share('choice_idx_agent')}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["prepare", "score"])
    parser.add_argument("--summer", default=SUMMER)
    parser.add_argument("--registry", default="../CT_Open/live/registry_records.jsonl")
    parser.add_argument("--tables", default="data/derived")
    parser.add_argument("--folder", default=str(FOLDER))
    parser.add_argument("--text", default="entries/check-summer-2026-text/predictions.csv")
    parser.add_argument("--agent", default="entries/check-summer-2026-agent/predictions.csv")
    args = parser.parse_args()
    prepare(args) if args.step == "prepare" else score(args)


if __name__ == "__main__":
    main()
