"""Read CT Open benchmarks, write predictions in its format, and score them.

CT Open (https://github.com/ClinicalTrial-OpenChallenge/CT_Open) ships its
data as Python pickles. A benchmark is a dict keyed by (nct_id, endpoint)
whose values hold, among other things:

    question_list_of_lists   one list of answer options per question
    answer_list_of_lists     the correct option for each question
    meta_label               how the study arms are described

A prediction is keyed by (nct_id, endpoint, question_idx) and is a string
starting with "DECISION: (p0, p1[, p2])", one confidence per answer option.

Clone their repository next to this one to get the data. It is not copied
here (their data licence is CC BY 4.0, their code Apache 2.0).
"""

from __future__ import annotations

import ast
import math
import pickle
from pathlib import Path

import pandas as pd

from .store import Store
from . import trials

IMPLICIT_ARMS = {"no_arm", "no_distinguishable_arm"}
EXPLICIT_ARMS = {"distinguishable_arm", "single_arm"}
CATEGORIES = ["Endpoint", "Superiority", "ComparativeEffect"]


# ---- loading -------------------------------------------------------------

class _DataOnly(pickle.Unpickler):
    """Refuses every import, so a pickle can only produce plain Python data."""

    def find_class(self, module, name):
        raise pickle.UnpicklingError(
            f"This file wants to load {module}.{name}. Only plain data is allowed."
        )


def load(*paths: str | Path) -> dict:
    """Load one benchmark, or several part files merged into one (the training set)."""
    merged: dict = {}
    for path in paths:
        with open(path, "rb") as handle:
            part = _DataOnly(handle).load()
        if not isinstance(part, dict):
            raise ValueError(f"{path} does not hold a benchmark dictionary")
        merged.update(part)
    return merged


# ---- questions ------------------------------------------------------------

def category(meta_label: str, n_options: int) -> str:
    """Same rule as CT Open's evaluation.py."""
    if meta_label in IMPLICIT_ARMS and n_options == 2:
        return "Endpoint"
    if meta_label in EXPLICIT_ARMS and n_options == 2:
        return "Superiority"
    if meta_label in EXPLICIT_ARMS and n_options == 3:
        return "ComparativeEffect"
    raise ValueError(f"No category for meta_label={meta_label!r} with {n_options} options")


def questions(benchmark: dict) -> pd.DataFrame:
    """One row per question. `answer_idx` is the position of the correct option."""
    rows = []
    for (nct_id, endpoint), item in benchmark.items():
        measure, outcome_type = _endpoint_fields(endpoint)
        for idx, options in enumerate(item["question_list_of_lists"]):
            answer = item["answer_list_of_lists"][idx]
            rows.append(
                {
                    "nct_id": nct_id,
                    "endpoint": endpoint,
                    "question_idx": idx,
                    "category": category(item["meta_label"], len(options)),
                    "n_options": len(options),
                    "answer_idx": options.index(answer),
                    "measure": measure,
                    "outcome_type": outcome_type,
                    "brief_title": item.get("brief_title"),
                }
            )
    return pd.DataFrame(rows)


def _endpoint_fields(endpoint: str) -> tuple[str | None, str | None]:
    try:
        parsed = ast.literal_eval(endpoint)
        return parsed.get("measure"), parsed.get("outcome_type")
    except (ValueError, SyntaxError, AttributeError):
        return None, None


# ---- predictions ------------------------------------------------------------

def format_prediction(confidences, reason: str = "") -> str:
    """The string CT Open expects: a confidence per option, then optional reasoning."""
    values = [float(c) for c in confidences]
    if len(values) < 2 or any(v < 0 for v in values) or sum(values) <= 0:
        raise ValueError(f"Need two or more non-negative confidences, got {confidences!r}")
    decision = "(" + ", ".join(f"{v:.4f}" for v in values) + ")"
    return f"DECISION: {decision}\n\nREASON: {reason}".rstrip()


def parse_prediction(text: str) -> list[float]:
    """Read the confidences back, normalised to sum to one. Mirrors CT Open's parsing."""
    clean = text.replace("*", "").replace("#", "").replace("```python", "").replace("```", "")
    first_line = clean.split("DECISION:")[-1].strip().split("\n")[0].strip()
    raw = [float(v) for v in ast.literal_eval(first_line.split(")")[0] + ")")]
    total = sum(raw)
    clipped = [min(max(v / total, 1e-12), 1.0) for v in raw]
    return [v / sum(clipped) for v in clipped]


def predictions_from_frame(frame: pd.DataFrame, confidence_column: str = "confidences") -> dict:
    """Turn a questions table with a column of confidence lists into CT Open's dict."""
    return {
        (row["nct_id"], row["endpoint"], int(row["question_idx"])): format_prediction(
            row[confidence_column], row.get("reason", "") or ""
        )
        for row in frame.to_dict("records")
    }


def write_predictions(predictions: dict, path: str | Path) -> None:
    with open(path, "wb") as handle:
        pickle.dump(predictions, handle)


# ---- scoring ----------------------------------------------------------------

def score(predictions: dict, benchmark: dict) -> dict:
    """Weighted accuracy, macro-F1 and cross-entropy per category and overall.

    Follows the logic of CT Open's evaluation.py for a single run, without
    needing scikit-learn. For a number to report publicly, also run theirs.
    """
    table = questions(benchmark).set_index(["nct_id", "endpoint", "question_idx"])
    per_category: dict[str, dict[str, list]] = {c: {"true": [], "pred": [], "p": []} for c in CATEGORIES}
    for key, text in predictions.items():
        if key not in table.index:
            raise KeyError(f"Prediction for a question that is not in the benchmark: {key[0]}")
        row = table.loc[key]
        probs = parse_prediction(text)
        if len(probs) != row["n_options"]:
            raise ValueError(f"{key[0]}: {len(probs)} confidences for {row['n_options']} options")
        bucket = per_category[row["category"]]
        bucket["true"].append(int(row["answer_idx"]))
        bucket["pred"].append(max(range(len(probs)), key=probs.__getitem__))
        bucket["p"].append(probs[int(row["answer_idx"])])

    result = {}
    for cat, bucket in per_category.items():
        if not bucket["true"]:
            continue
        result[cat] = {
            "n": len(bucket["true"]),
            "Weighted_Accuracy": _balanced_accuracy(bucket["true"], bucket["pred"]),
            "Macro-F1": _macro_f1(bucket["true"], bucket["pred"]),
            "Cross_Entropy": sum(-math.log(max(p, 1e-12)) for p in bucket["p"]) / len(bucket["p"]),
        }
    if result:
        result["overall"] = {
            metric: sum(result[c][metric] for c in result) / len(result)
            for metric in ("Weighted_Accuracy", "Macro-F1", "Cross_Entropy")
        }
    return result


def _balanced_accuracy(true: list[int], pred: list[int]) -> float:
    per_class = []
    for cls in set(true):
        hits = [p == cls for t, p in zip(true, pred) if t == cls]
        per_class.append(sum(hits) / len(hits))
    return sum(per_class) / len(per_class)


def _macro_f1(true: list[int], pred: list[int]) -> float:
    scores = []
    for cls in set(true) | set(pred):
        tp = sum(t == cls and p == cls for t, p in zip(true, pred))
        fp = sum(t != cls and p == cls for t, p in zip(true, pred))
        fn = sum(t == cls and p != cls for t, p in zip(true, pred))
        scores.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(scores) / len(scores)


# ---- baselines --------------------------------------------------------------

def _rates(train_q: pd.DataFrame, by: list[str]) -> dict:
    """Smoothed share of each answer position within each group."""
    out = {}
    for key, group in train_q.groupby(by):
        n_options = int(group["n_options"].iloc[0])
        counts = [int((group["answer_idx"] == i).sum()) + 1 for i in range(n_options)]
        out[key if isinstance(key, tuple) else (key,)] = [c / sum(counts) for c in counts]
    return out


def prior_baseline(train: dict, test: dict) -> dict:
    """Predict, for every question, how often each answer was right in training.

    This is the floor. Anything that does not beat it has learned nothing
    about the individual trial.
    """
    rates = _rates(questions(train), ["category"])
    test_q = questions(test)
    test_q["confidences"] = [rates[(c,)] for c in test_q["category"]]
    test_q["reason"] = "Answer frequencies from the training set."
    return predictions_from_frame(test_q)


def genetic_support(store: Store, nct_ids) -> pd.DataFrame:
    """Per trial: is it linked to a target, and did any target have genetic support at start?

    support is 'none linked' (trial or its drug targets not found), 'no' or 'yes'.
    """
    rows = []
    for nct_id in sorted(set(nct_ids)):
        links = store.trial_links(nct_id)
        if links.empty:
            rows.append({"nct_id": nct_id, "support": "none linked", "max_asof_score": None})
            continue
        table = trials.features(store, links)
        known = table["known_at_start"].fillna(False).astype(bool)
        best = table["asof_score"].max()
        rows.append(
            {
                "nct_id": nct_id,
                "support": "yes" if known.any() else "no",
                "max_asof_score": None if pd.isna(best) else float(best),
            }
        )
    return pd.DataFrame(rows, columns=["nct_id", "support", "max_asof_score"])


def genetics_baseline(train: dict, test: dict, store: Store) -> dict:
    """Like the prior baseline, but with separate answer frequencies by genetic support.

    The only trial-specific input is whether a drug target had genetic
    evidence for the trial's disease when the trial started. If this beats
    the prior baseline, dated genetic evidence carries signal on this task.
    """
    train_q, test_q = questions(train), questions(test)
    support = genetic_support(store, pd.concat([train_q["nct_id"], test_q["nct_id"]]))
    train_q = train_q.merge(support, on="nct_id", how="left")
    test_q = test_q.merge(support, on="nct_id", how="left")
    by_support = _rates(train_q, ["category", "support"])
    fallback = _rates(train_q, ["category"])
    test_q["confidences"] = [
        by_support.get((c, s), fallback[(c,)]) for c, s in zip(test_q["category"], test_q["support"])
    ]
    test_q["reason"] = "Answer frequencies in training, split by genetic support at trial start: " + test_q["support"]
    return predictions_from_frame(test_q)
