"""The model behind a live CT Open entry: one score per question, then hard choices.

ct-open.net takes one letter per question and ranks by macro-F1 and balanced
accuracy. So what matters is the order of questions and how many get each
answer, not calibrated probabilities.

Score. For every question, the modelled chance that option a) is right:
"at least one arm met the endpoint", "the treatment arm is superior", and,
for three-way questions, "the comparator is significantly worse" (that is,
the treatment won). One L2-penalised logistic regression per question type
(`model.fit_softmax` with two classes). The three-way model is fitted on
three-way and superiority questions together, with a column marking the
three-way ones: both ask whether the treatment arm won, and superiority
questions are more numerous.

Choice (`choose`). Within a question type, a question gets answer a) when
its score is above a threshold, otherwise the alternative: b) for two-option
questions, c) "no difference" for three-way questions. b) "the treatment is
significantly worse" is never answered: it is 2 to 4% of answers, the model
has no signal for it, and ct-open.net scores three-way questions as "any
difference" against "no difference", so the direction is not scored.

The threshold is the share of a) answers in the data the model was fitted
on (`shares`). Reason: the site ranks by balanced accuracy and macro-F1,
which reward getting both classes right whatever their mix. For balanced
accuracy the best cut is where a question is more likely a) than the fit
data's average question, and that does not move when a live round has a
different mix of answers. On Winter 2025 this rule and "above 0.5" both did
clearly better than a threshold copied from another live round
(`thresholds`), which the first version of the entry used; on held-out
training all three are level. See docs/RESULTS.md, 2026-11-24.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import model, regfeat

FEATURES = regfeat.STRUCTURED + regfeat.QUESTION + regfeat.GENETICS
L2 = 10.0
THREE_WAY = "ComparativeEffect"
REST = {"Endpoint": 1, "Superiority": 1, THREE_WAY: 2}  # the answer given when not a)
MARK = "is_three_way"


def _binary(rows: pd.DataFrame, features: list[str], l2: float, weights) -> np.ndarray:
    X = model.design(rows, "support", features)
    y = (rows["answer_idx"].astype(int) == 0).astype(int).to_numpy()
    sw = None if weights is None else np.asarray(weights.loc[rows.index], float)
    return model.fit_softmax(X, y, 2, l2=l2, sample_weight=sw)


def fit(train: pd.DataFrame, features: list[str] = FEATURES, l2: float = L2,
        pool_three_way: bool = True, weights: pd.Series | None = None) -> dict:
    """One model per question type present in `train` (a table from `regfeat.attach`, with answers).

    `weights`: an optional weight per row of `train` (same index), for example
    to count questions from live rounds more than training questions.
    """
    if train["answer_idx"].isna().any():
        raise ValueError("Every training question needs an answer")
    out = {"features": list(features), "l2": l2, "pool_three_way": pool_three_way, "weights": {}}
    for cat, rows in train.groupby("category"):
        if cat == THREE_WAY and pool_three_way:
            rows = train[train["category"].isin([THREE_WAY, "Superiority"])]
            rows = rows.assign(**{MARK: (rows["category"] == THREE_WAY).astype(float)})
            out["weights"][cat] = _binary(rows, list(features) + [MARK], l2, weights)
        else:
            out["weights"][cat] = _binary(rows, list(features), l2, weights)
    return out


def score(fitted: dict, q: pd.DataFrame) -> pd.Series:
    """The modelled chance that option a) is right, per row of `q`."""
    out = pd.Series(np.nan, index=q.index, dtype=float)
    for cat, rows in q.groupby("category"):
        if cat not in fitted["weights"]:
            raise ValueError(f"No model for question type {cat!r}: it was not in the training table")
        feats = list(fitted["features"])
        if cat == THREE_WAY and fitted["pool_three_way"]:
            rows, feats = rows.assign(**{MARK: 1.0}), feats + [MARK]
        X = model.design(rows, "support", feats)
        out.loc[rows.index] = model.predict_softmax(X, fitted["weights"][cat])[:, 1]
    return out


def shares(*tables: pd.DataFrame) -> dict[str, float]:
    """Per question type, the share of questions whose right answer was a), over all `tables` together."""
    q = pd.concat(tables, ignore_index=True)
    return {cat: float((rows["answer_idx"].astype(int) == 0).mean()) for cat, rows in q.groupby("category")}


def quota(scores, share: float, rest: int) -> np.ndarray:
    """Answer 0 for the `share` of rows with the highest scores, `rest` for the others.

    Ties are broken by row order, so the result is the same on every run.
    """
    s = np.asarray(scores, float)
    if not 0.0 <= share <= 1.0:
        raise ValueError(f"share must be between 0 and 1, got {share}")
    if np.isnan(s).any():
        raise ValueError("Scores contain missing values")
    out = np.full(len(s), rest, dtype=int)
    out[np.argsort(-s, kind="stable")[:int(round(share * len(s)))]] = 0
    return out


def thresholds(reference: pd.DataFrame, scores: pd.Series) -> dict[str, float]:
    """Per question type, the score above which lies the share of reference questions answered a).

    `reference` holds completed rounds with answers, `scores` their scores from
    the same model that will score the new round.
    """
    out = {}
    for cat, rows in reference.groupby("category"):
        share = float((rows["answer_idx"].astype(int) == 0).mean())
        s = np.sort(scores.loc[rows.index].to_numpy(float))[::-1]
        n = int(round(share * len(s)))
        if n == 0:
            out[cat] = float("inf")
        elif n == len(s):
            out[cat] = float("-inf")
        else:
            out[cat] = float((s[n - 1] + s[n]) / 2)  # halfway between the last a) and the first other
    return out


def choose(q: pd.DataFrame, scores: pd.Series, threshold: dict[str, float]) -> pd.Series:
    """One answer position per question: a) above the question type's threshold, else the alternative."""
    if scores.loc[q.index].isna().any():
        raise ValueError("Scores contain missing values")
    out = pd.Series(-1, index=q.index, dtype=int)
    for cat, rows in q.groupby("category"):
        if cat not in threshold:
            raise ValueError(f"No threshold given for question type {cat!r}")
        out.loc[rows.index] = np.where(scores.loc[rows.index] > threshold[cat], 0, REST[cat])
    return out


def choose_by_share(q: pd.DataFrame, scores: pd.Series, share_of_a: dict[str, float]) -> pd.Series:
    """Like `choose`, with a fixed share of each question type answered a). For checks on scored rounds."""
    out = pd.Series(-1, index=q.index, dtype=int)
    for cat, rows in q.groupby("category"):
        out.loc[rows.index] = quota(scores.loc[rows.index], share_of_a[cat], REST[cat])
    return out
