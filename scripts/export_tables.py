"""Write the question tables as plain files, so a check can run where the store is not.

    python scripts/export_tables.py

Writes to data/derived/ (not committed):
    entry_tables.csv.gz   one row per question: round, keys, answer, the entry model's features
    question_text.csv.gz  same rows (column `row`): the outcome measure's text and the answer options
    trial_text.csv.gz     one row per trial: title, conditions, interventions, arms, summary

Rounds: train, winter25, summer25, summer26 and, with the live files present, winter27.
Only registry fields that describe the plan of a trial are exported, never
status, dates, enrolment or results.
"""

from __future__ import annotations

import argparse
import ast
import json

import pandas as pd

import entry_checks as ec
from target_asof import ctopen, entry, features, regfeat, registry


def trial_text(nct_id: str, record: dict) -> dict:
    p = record.get("protocolSection", {}) or {}
    ident = p.get("identificationModule", {}) or {}
    arms = p.get("armsInterventionsModule", {}) or {}
    derived = record.get("derivedSection", {}) or {}
    mesh = lambda key: [t.get("term", "") for t in ((derived.get(key) or {}).get("meshes") or [])]
    join = lambda items: " ; ".join(str(i) for i in items if i)
    return {
        "nct_id": nct_id,
        "title": join([ident.get("briefTitle"), ident.get("officialTitle")]),
        "conditions": join(((p.get("conditionsModule", {}) or {}).get("conditions") or [])
                           + ((p.get("conditionsModule", {}) or {}).get("keywords") or [])
                           + mesh("conditionBrowseModule")),
        "interventions": join([f"{i.get('type', '')} {i.get('name', '')}" for i in arms.get("interventions") or []]
                              + mesh("interventionBrowseModule")),
        "arms": join([f"{a.get('type', '')} {a.get('label', '')}: {a.get('description', '')}"
                      for a in arms.get("armGroups") or []]),
        "summary": (p.get("descriptionModule", {}) or {}).get("briefSummary") or "",
    }


def old_question_text(bench: dict) -> list[dict]:
    rows = []
    for (nct_id, endpoint), item in bench.items():
        try:
            parsed = ast.literal_eval(endpoint)
        except (ValueError, SyntaxError):
            parsed = {}
        text = " ; ".join(str(parsed.get(k) or "") for k in ("measure", "description", "timeFrame"))
        for options in item["question_list_of_lists"]:
            rows.append({"measure_text": text, "options_text": " ; ".join(map(str, options))})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ctopen", default="../CT_Open")
    parser.add_argument("--db", default="target_asof.sqlite")
    parser.add_argument("--cache", default="data/derived/trial_features_26.09.csv")
    parser.add_argument("--live", default="winter_2027", help="prefix of the live round's files in <ctopen>/live")
    parser.add_argument("--out", default="data/derived")
    args = parser.parse_args()
    d, live_dir = args.ctopen + "/datasets/", args.ctopen + "/live/"
    records = registry.load(live_dir + "registry_records.jsonl")
    trials = regfeat.trial_table(records)
    files = {"train": [d + f"Train_2025_part{i}.pickle" for i in (1, 2, 3)], "winter25": [d + "Winter_2025.pickle"],
             "summer25": [d + "Summer_2025.pickle"], "summer26": [live_dir + "summer_2026_with_answers.pickle"]}
    tables, texts = [], []
    for name, paths in files.items():
        bench = ctopen.load(*paths)
        q = features.build_registry(bench, trials, args.db, args.cache)
        text = old_question_text(bench)
        assert len(text) == len(q)
        tables.append(q.assign(round=name, question_id=""))
        texts += text
    try:
        questions = ctopen.load_live(f"{live_dir}{args.live}_questions.json")
        with open(f"{live_dir}{args.live}_auxiliary.json", encoding="utf-8") as handle:
            aux = {str(k).upper(): v for k, v in json.load(handle).items()}
    except FileNotFoundError:
        print("no live round files found; exporting past rounds only")
    else:
        q = features.build_registry_live(questions, regfeat.trial_table(aux), args.db, args.cache)
        tables.append(q.assign(round=args.live.replace("_20", "")))
        for item in questions.values():
            m = item.get("outcome_measure") if isinstance(item.get("outcome_measure"), dict) else {}
            texts.append({"measure_text": " ; ".join(str(m.get(k) or "") for k in ("measure", "description", "timeFrame")),
                          "options_text": " ; ".join(map(str, item["question_options"]))})
        records = {**records, **aux}
    keep = ["round", "question_id", "nct_id", "category", "n_options", "answer_idx", "support"] + entry.FEATURES
    out = pd.concat(tables, ignore_index=True)[keep]
    out.insert(0, "row", range(len(out)))
    out.to_csv(f"{args.out}/entry_tables.csv.gz", index=False)
    pd.DataFrame(texts).assign(row=range(len(texts)))[["row", "measure_text", "options_text"]].to_csv(
        f"{args.out}/question_text.csv.gz", index=False)
    wanted = sorted(set(out["nct_id"]))
    pd.DataFrame([trial_text(n, records[n]) for n in wanted if n in records]).to_csv(
        f"{args.out}/trial_text.csv.gz", index=False)
    print(out["round"].value_counts().to_dict(), "| trials with text:", sum(n in records for n in wanted), "of", len(wanted))


if __name__ == "__main__":
    main()
