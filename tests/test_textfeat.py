"""Text features. Skipped where scikit-learn is not installed."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")

from target_asof import entry, textfeat  # noqa: E402


def table(n_trials=240, seed=0, tell=True):
    """Trials whose title says 'lipid' answer a) more often, if `tell`. Three questions per trial."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_trials):
        lipid = bool(rng.integers(0, 2))
        for j, cat in enumerate(["Endpoint", "Superiority", "ComparativeEffect"]):
            won = rng.random() < ((0.85 if lipid else 0.15) if tell else 0.5)
            rows.append({"nct_id": f"NCT{i:08d}", "category": cat, "answer_idx": 0 if won else entry.REST[cat],
                         "title": ("lipid lowering study " if lipid else "tumour survival study ") + f"site{i % 7}",
                         "unique": f"word{i}x{j} filler filler"})
    return pd.DataFrame(rows)


def test_column_ranks_new_trials_by_what_the_words_say():
    fit_q, fresh = table(), table(seed=1)
    inside, outside = textfeat.column(fit_q, {"fresh": fresh}, "title")
    assert inside.notna().all() and outside["fresh"].notna().all()
    lipid = fresh["title"].str.contains("lipid")
    assert outside["fresh"][lipid].mean() > outside["fresh"][~lipid].mean() + 0.5
    assert inside[fit_q["title"].str.contains("lipid")].mean() > inside[~fit_q["title"].str.contains("lipid")].mean()


def test_fitted_rows_are_scored_out_of_fold():
    # Each trial has a word no other trial has and answers are coin flips. A model scoring its own
    # training rows could look the answer up; out of fold it cannot, so the column must not follow the answer.
    q = table(tell=False)
    q["title"] = [f"only{n} " * 3 for n in q["nct_id"]]
    q2 = pd.concat([q] * 4, ignore_index=True)   # every trial four times, same id, so its word is kept
    inside, _ = textfeat.column(q2, {}, "title")
    won = q2["answer_idx"] == 0
    assert abs(inside[won].mean() - inside[~won].mean()) < 0.2


def test_add_gives_one_column_per_field_and_leaves_inputs_alone():
    fit_q, fresh = table(), table(seed=1)
    a, others = textfeat.add(fit_q, {"fresh": fresh}, ["title", "unique"])
    assert {"t_title", "t_unique"} <= set(a.columns) and {"t_title", "t_unique"} <= set(others["fresh"].columns)
    assert "t_title" not in fit_q.columns and "t_title" not in fresh.columns
    fitted = entry.fit(a, ["t_title"], l2=1.0)
    s = entry.score(fitted, others["fresh"])
    lipid = fresh["title"].str.contains("lipid")
    assert s[lipid].mean() > s[~lipid].mean() + 0.3


def test_refuses_duplicate_index_and_unknown_question_type():
    fit_q = table()
    with pytest.raises(ValueError, match="unique index"):
        textfeat.column(pd.concat([fit_q, fit_q]), {}, "title")
    with pytest.raises(ValueError, match="question types"):
        textfeat.column(fit_q[fit_q["category"] != "Endpoint"].reset_index(drop=True), {"x": fit_q}, "title")
