"""The entry model: scores, thresholds from reference rounds, hard choices."""

import numpy as np
import pandas as pd
import pytest

from target_asof import entry

FEATS = ["x"]


def table(n=400, seed=0, three_way_signal=True):
    """Questions of all three types. Feature x raises the chance that a) is right."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        cat = ["Endpoint", "Superiority", "ComparativeEffect"][i % 3]
        x = float(rng.integers(0, 2))
        informative = three_way_signal or cat != "ComparativeEffect"
        p = 0.2 + 0.6 * x if informative else 0.5
        won = rng.random() < p
        rest = entry.REST[cat]
        rows.append({"nct_id": f"NCT{i // 2:08d}", "category": cat, "n_options": 3 if rest == 2 else 2,
                     "answer_idx": 0 if won else rest, "x": x})
    return pd.DataFrame(rows)


def test_score_follows_the_feature_for_every_question_type():
    q = table()
    s = entry.score(entry.fit(q, FEATS, l2=1.0), q)
    assert s.between(0, 1).all()
    for cat, rows in q.groupby("category"):
        assert s[rows.index][rows["x"] == 1].mean() > s[rows.index][rows["x"] == 0].mean() + 0.3, cat


def test_three_way_model_borrows_from_superiority_questions():
    q = table(three_way_signal=False)
    three = q[q["category"] == entry.THREE_WAY]
    gap = {}
    for pooled in (False, True):
        s = entry.score(entry.fit(q, FEATS, l2=1.0, pool_three_way=pooled), three)
        gap[pooled] = s[three["x"] == 1].mean() - s[three["x"] == 0].mean()
    assert gap[True] > gap[False] + 0.1


def test_three_way_b_answers_count_as_not_a():
    q = table()
    q.loc[(q["category"] == entry.THREE_WAY) & (q["answer_idx"] == 2) & (q.index % 5 == 0), "answer_idx"] = 1
    s = entry.score(entry.fit(q, FEATS), q)
    assert s.notna().all()


def test_weights_change_the_fit():
    q = table()
    w = pd.Series(np.where(q["x"] == 1, 5.0, 1.0), index=q.index)
    plain, weighted = entry.fit(q, FEATS), entry.fit(q, FEATS, weights=w)
    assert not np.allclose(plain["weights"]["Endpoint"], weighted["weights"]["Endpoint"])


def test_fit_refuses_questions_without_answers():
    q = table()
    q["answer_idx"] = q["answer_idx"].astype(object)
    q.loc[0, "answer_idx"] = None
    with pytest.raises(ValueError, match="needs an answer"):
        entry.fit(q, FEATS)


def test_score_refuses_a_question_type_it_was_not_fitted_on():
    q = table()
    fitted = entry.fit(q[q["category"] != "Endpoint"], FEATS)
    with pytest.raises(ValueError, match="No model"):
        entry.score(fitted, q)


def test_thresholds_reproduce_the_share_of_a_in_the_reference_round():
    ref = pd.DataFrame({"category": ["Superiority"] * 10, "answer_idx": [0] * 3 + [1] * 7})
    scores = pd.Series(np.linspace(0.05, 0.95, 10))
    t = entry.thresholds(ref, scores)
    assert (scores > t["Superiority"]).sum() == 3
    choice = entry.choose(ref, scores, t)
    assert (choice == 0).sum() == 3 and set(choice) == {0, 1}


def test_thresholds_when_no_or_every_reference_answer_is_a():
    scores = pd.Series([0.2, 0.8])
    none = pd.DataFrame({"category": ["Endpoint"] * 2, "answer_idx": [1, 1]})
    every = pd.DataFrame({"category": ["Endpoint"] * 2, "answer_idx": [0, 0]})
    assert (entry.choose(none, scores, entry.thresholds(none, scores)) == 1).all()
    assert (entry.choose(every, scores, entry.thresholds(every, scores)) == 0).all()


def test_choose_never_answers_b_on_three_way_questions():
    q = pd.DataFrame({"category": [entry.THREE_WAY] * 4 + ["Endpoint"] * 2})
    scores = pd.Series([0.9, 0.1, 0.6, 0.4, 0.9, 0.1])
    choice = entry.choose(q, scores, {entry.THREE_WAY: 0.5, "Endpoint": 0.5})
    assert choice.tolist() == [0, 2, 0, 2, 0, 1]


def test_choose_needs_a_threshold_for_every_type_and_complete_scores():
    q = pd.DataFrame({"category": ["Endpoint", "Superiority"]})
    with pytest.raises(ValueError, match="No threshold"):
        entry.choose(q, pd.Series([0.5, 0.5]), {"Endpoint": 0.5})
    with pytest.raises(ValueError, match="missing"):
        entry.choose(q, pd.Series([0.5, np.nan]), {"Endpoint": 0.5, "Superiority": 0.5})


def test_quota_takes_the_top_share_and_breaks_ties_by_row_order():
    assert entry.quota([0.1, 0.9, 0.5, 0.7], 0.5, 1).tolist() == [1, 0, 1, 0]
    assert entry.quota([0.5, 0.5, 0.5, 0.5], 0.5, 2).tolist() == [0, 0, 2, 2]
    assert entry.quota([0.3, 0.2], 0.0, 1).tolist() == [1, 1]
    with pytest.raises(ValueError):
        entry.quota([0.3, 0.2], 1.5, 1)
    with pytest.raises(ValueError):
        entry.quota([0.3, np.nan], 0.5, 1)


def test_shares_pool_rounds():
    a = pd.DataFrame({"category": ["Endpoint"] * 2, "answer_idx": [0, 0]})
    b = pd.DataFrame({"category": ["Endpoint"] * 2, "answer_idx": [1, 1]})
    assert entry.shares(a, b) == {"Endpoint": 0.5}
