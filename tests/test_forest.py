"""The forest scorer. Skipped where scikit-learn is not installed."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")

from target_asof import entry, forest  # noqa: E402
from test_entry import table  # noqa: E402


def test_forest_score_follows_the_feature_and_has_out_of_bag_scores():
    q = table(n=600)
    fitted = forest.fit(q, ["x"], leaf=5, trees=50)
    assert fitted["out_of_bag"].notna().all() and fitted["out_of_bag"].between(0, 1).all()
    fresh = table(n=300, seed=1)
    s = forest.score(fitted, fresh)
    for cat, rows in fresh.groupby("category"):
        assert s[rows.index][rows["x"] == 1].mean() > s[rows.index][rows["x"] == 0].mean() + 0.3, cat


def test_same_seed_same_scores():
    q = table()
    a = forest.score(forest.fit(q, ["x"], trees=50), q)
    b = forest.score(forest.fit(q, ["x"], trees=50), q)
    assert np.allclose(a, b)


def test_out_of_bag_is_less_confident_than_scoring_the_fitted_rows():
    rng = np.random.default_rng(0)
    q = table(n=300)
    q["noise"] = rng.random(len(q))          # a feature a forest can memorise
    fitted = forest.fit(q, ["x", "noise"], leaf=1, trees=100)
    y = (q["answer_idx"] == 0).astype(float)
    fitted_error = ((forest.score(fitted, q) - y) ** 2).mean()
    honest_error = ((forest.out_of_bag(fitted, q.index) - y) ** 2).mean()
    assert fitted_error < honest_error


def test_average_needs_the_same_rows():
    a = pd.Series([0.2, 0.8])
    assert forest.average(a, pd.Series([0.4, 0.4])).tolist() == pytest.approx([0.3, 0.6])
    with pytest.raises(ValueError):
        forest.average(a, pd.Series([0.4, 0.4], index=[5, 6]))


def test_forest_refuses_unknown_type_and_missing_answers():
    q = table()
    fitted = forest.fit(q[q["category"] != "Endpoint"], ["x"], trees=50)
    with pytest.raises(ValueError, match="No forest"):
        forest.score(fitted, q)
    q["answer_idx"] = q["answer_idx"].astype(object)
    q.loc[0, "answer_idx"] = None
    with pytest.raises(ValueError, match="needs an answer"):
        forest.fit(q, ["x"], trees=50)
