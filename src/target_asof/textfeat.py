"""Text features for the entry model: what the words of a trial's record say about its questions.

Needs scikit-learn. For each text field, a TF-IDF bag of words and word
pairs and a penalised logistic regression from it to "option a) is right".
That model's log-odds become one column of the entry model, `t_<field>`.

Out of fold. For the rows the entry model is fitted on, the column is made
by a text model that did not see that trial (folds by trial). Otherwise the
column would be a copy of the answer for the fitted rows and the entry
model would lean on it far too much. Rows of other rounds get the column
from the text model fitted on all fitting rows.

Fields (written by scripts/export_tables.py):
    measure_text   the outcome measure asked about: name, description, time frame
    title          brief and official title
    conditions     conditions, keywords and their MeSH terms
    summary        the brief summary
Tried and left out because they did not help on held-out training: the
answer options, the intervention names, the arm descriptions.

What the models pick up is mostly disease area and kind of endpoint
(lipids, HbA1c and psoriasis scores up; survival, cancer and Alzheimer's
down). See docs/RESULTS.md, 2026-11-24.

Caution: the text of past rounds was downloaded after those trials
finished, the text of a live round before. Wording about results was rare
in both (about 0.2 to 0.5% of trials) but the two are not identical sources.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import entry

FIELDS = ["measure_text", "title", "conditions", "summary"]
COLUMNS = [f"t_{f}" for f in FIELDS]
FEATURES = entry.FEATURES + COLUMNS


def _fit_rows(q: pd.DataFrame, cat: str) -> pd.DataFrame:
    """The rows a question type's text model is fitted on (three-way borrows superiority questions, as in `entry`)."""
    if cat == entry.THREE_WAY:
        return q[q["category"].isin([entry.THREE_WAY, "Superiority"])]
    return q[q["category"] == cat]


def _log_odds(train_rows: pd.DataFrame, targets: list[pd.DataFrame], field: str, C: float) -> list[np.ndarray]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    vec = TfidfVectorizer(sublinear_tf=True, min_df=3, ngram_range=(1, 2), max_features=50000, stop_words="english")
    X = vec.fit_transform(train_rows[field].fillna("").astype(str))
    y = (train_rows["answer_idx"].astype(int) == 0).astype(int)
    clf = LogisticRegression(C=C, max_iter=2000).fit(X, y)
    return [clf.decision_function(vec.transform(t[field].fillna("").astype(str))) if len(t) else np.array([])
            for t in targets]


def column(fit_q: pd.DataFrame, others: dict[str, pd.DataFrame], field: str, folds: int = 5, C: float = 0.3):
    """One text column: out of fold for `fit_q`, from the full fit for each table in `others`."""
    from sklearn.model_selection import GroupKFold
    if not fit_q.index.is_unique or any(not o.index.is_unique for o in others.values()):
        raise ValueError("Tables need a unique index")
    fit_out = pd.Series(np.nan, index=fit_q.index, dtype=float)
    other_out = {name: pd.Series(np.nan, index=o.index, dtype=float) for name, o in others.items()}
    for cat in sorted(fit_q["category"].unique()):
        rows = _fit_rows(fit_q, cat)
        for train_idx, test_idx in GroupKFold(folds).split(rows, groups=rows["nct_id"]):
            test = rows.iloc[test_idx]
            test = test[test["category"] == cat]
            fit_out.loc[test.index] = _log_odds(rows.iloc[train_idx], [test], field, C)[0]
        targets = [o[o["category"] == cat] for o in others.values()]
        for name, target, pred in zip(others, targets, _log_odds(rows, targets, field, C)):
            other_out[name].loc[target.index] = pred
    for name, o in others.items():
        missing = set(o["category"]) - set(fit_q["category"])
        if missing:
            raise ValueError(f"Table {name!r} has question types the fitting table lacks: {sorted(missing)}")
    return fit_out, other_out


def add(fit_q: pd.DataFrame, others: dict[str, pd.DataFrame], fields: list[str] = FIELDS):
    """Copies of the tables with a `t_<field>` column per field."""
    fit_q = fit_q.copy()
    others = {k: v.copy() for k, v in others.items()}
    for field in fields:
        f, o = column(fit_q, others, field)
        fit_q[f"t_{field}"] = f
        for name in others:
            others[name][f"t_{field}"] = o[name]
    return fit_q, others
