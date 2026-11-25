"""A random forest giving the same kind of score as `entry`, and the average of the two.

Needs scikit-learn, which the rest of the package does not. One forest per
question type on the same features as `entry`; the three-way forest is fitted
on three-way and superiority questions together, with a column marking the
three-way ones.

Out-of-bag scores. A forest's scores for rows it was grown on are too
confident. When a round is both fitted on and used to set answer thresholds
(`entry.thresholds`), its scores must come from `out_of_bag`: each row scored
only by the trees that did not see it.

The average (`average`) is the plain mean of the two chances. It is not a
rank average on purpose: ranks depend on which other questions are in the
table, and a live round's question file is not composed like a scored round.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import entry

LEAF = 20       # chosen on held-out training, see docs/RESULTS.md
TREES = 500


def _matrix(rows: pd.DataFrame, features: list[str], three_way_mark) -> np.ndarray:
    X = rows[features].to_numpy(float)
    return X if three_way_mark is None else np.column_stack([X, np.asarray(three_way_mark, float)])


def fit(train: pd.DataFrame, features: list[str] = entry.FEATURES, leaf: int = LEAF, trees: int = TREES,
        seed: int = 0) -> dict:
    """One forest per question type in `train`, and an out-of-bag score for every row of `train`."""
    from sklearn.ensemble import RandomForestClassifier
    if train["answer_idx"].isna().any():
        raise ValueError("Every training question needs an answer")
    forests = {}
    oob = pd.Series(np.nan, index=train.index, dtype=float)
    for cat in sorted(train["category"].unique()):
        if cat == entry.THREE_WAY:
            rows = train[train["category"].isin([entry.THREE_WAY, "Superiority"])]
            X = _matrix(rows, features, rows["category"] == entry.THREE_WAY)
        else:
            rows = train[train["category"] == cat]
            X = _matrix(rows, features, None)
        y = (rows["answer_idx"].astype(int) == 0).astype(int).to_numpy()
        forest = RandomForestClassifier(n_estimators=trees, min_samples_leaf=leaf, max_features="sqrt",
                                        random_state=seed, n_jobs=-1, oob_score=True).fit(X, y)
        forests[cat] = forest
        own = (rows["category"] == cat).to_numpy()
        oob.loc[rows.index[own]] = forest.oob_decision_function_[own, 1]
    return {"features": list(features), "leaf": leaf, "trees": trees, "seed": seed, "forests": forests,
            "out_of_bag": oob}


def score(fitted: dict, q: pd.DataFrame) -> pd.Series:
    """The forest's chance that option a) is right, per row of `q`. Not for rows the forest was fitted on."""
    out = pd.Series(np.nan, index=q.index, dtype=float)
    for cat, rows in q.groupby("category"):
        if cat not in fitted["forests"]:
            raise ValueError(f"No forest for question type {cat!r}: it was not in the training table")
        mark = np.ones(len(rows)) if cat == entry.THREE_WAY else None
        out.loc[rows.index] = fitted["forests"][cat].predict_proba(_matrix(rows, fitted["features"], mark))[:, 1]
    return out


def out_of_bag(fitted: dict, rows_index) -> pd.Series:
    """Out-of-bag scores for rows of the training table, by their index there."""
    return fitted["out_of_bag"].loc[rows_index]


def average(a: pd.Series, b: pd.Series) -> pd.Series:
    """The mean of two scores for the same rows."""
    if not a.index.equals(b.index):
        raise ValueError("The two scores are not for the same rows")
    return (a + b) / 2
