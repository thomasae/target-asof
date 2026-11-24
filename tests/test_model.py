import numpy as np
import pandas as pd
import pytest

from target_asof import model


def frame(rows):
    """rows: (nct_id, support, answer_idx). All Superiority, two options. Made-up data."""
    return pd.DataFrame([
        {"nct_id": n, "support": s, "answer_idx": a, "category": "Superiority", "n_options": 2}
        for n, s, a in rows
    ])


def test_era_from_trial_id():
    assert model.era("NCT02000001") == "NCT03 or earlier"
    assert model.era("NCT04123456") == "NCT04"
    assert model.era("NCT05999999") == "NCT05+"
    assert model.era("NCT06000000") == "NCT05+"


def test_intercept_only_fit_matches_answer_shares():
    y = np.array([0] * 30 + [1] * 10 + [2] * 60)
    W = model.fit_softmax(np.ones((100, 1)), y, 3, l2=0.0)
    assert model.predict_softmax(np.ones((1, 1)), W)[0] == pytest.approx([0.3, 0.1, 0.6], abs=1e-6)


def test_support_raises_success_when_it_does_in_the_data():
    rows = [(f"NCT0300000{i}", "yes", 0) for i in range(8)] + [("NCT03000009", "yes", 1)]
    rows += [(f"NCT0310000{i}", "no", i % 2) for i in range(10)]
    q = frame(rows)
    m = model.fit(q, features=["support_yes", "support_none"], l2=0.1)
    probs = model.predict(m, frame([("NCT03000001", "yes", 0), ("NCT03100001", "no", 0)]))
    assert probs.iloc[0][0] > 0.75 and probs.iloc[1][0] == pytest.approx(0.5, abs=0.05)


def test_shift_priors_moves_class_balance():
    p = np.array([[0.5, 0.5], [0.8, 0.2]])
    shifted = model.shift_priors(p, [0.5, 0.5], [0.75, 0.25])
    assert shifted[0] == pytest.approx([0.75, 0.25])
    assert shifted.sum(axis=1) == pytest.approx([1, 1])
    assert shifted[1][0] > 0.8


def test_answer_frequencies_are_smoothed():
    q = frame([("NCT01", "no", 0), ("NCT02", "no", 0)])
    assert model.answer_frequencies(q)["Superiority"] == pytest.approx([0.75, 0.25])


def test_unknown_feature_is_refused():
    with pytest.raises(ValueError):
        model.design(frame([("NCT01", "no", 0)]), features=["phase"])


def test_time_split_holds_out_latest_trials_whole():
    q = frame([("NCT01000001", "no", 0), ("NCT01000001", "no", 1), ("NCT02000001", "no", 0),
               ("NCT03000001", "no", 0), ("NCT05000001", "no", 1), ("NCT05000001", "no", 0)])
    early, late = model.time_split(q, holdout=0.25)
    assert set(late["nct_id"]) == {"NCT05000001"} and len(late) == 2
    assert len(early) + len(late) == len(q)


def test_auc():
    assert model.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0
    assert model.auc([0.5, 0.5, 0.5, 0.5], [1, 0, 1, 0]) == 0.5


def test_sample_weight_equals_repeating_rows():
    X = np.column_stack([np.ones(6), [0, 0, 0, 1, 1, 1]])
    y = np.array([0, 0, 1, 0, 1, 1])
    w = np.array([1, 2, 1, 3, 1, 1])
    repeated = np.repeat(np.arange(6), w)
    a = model.fit_softmax(X, y, 2, l2=0.5, sample_weight=w)
    b = model.fit_softmax(X[repeated], y[repeated], 2, l2=0.5)
    assert a == pytest.approx(b, abs=1e-8)


def test_trial_weights_count_each_trial_once():
    q = frame([("NCT01", "no", 0)] * 4 + [("NCT02", "no", 1)])
    w = model.trial_weights(q)
    assert w.groupby(q["nct_id"]).sum().tolist() == pytest.approx([2.5, 2.5])
    assert w.mean() == pytest.approx(1.0)


def test_trial_weighting_stops_one_large_trial_dominating():
    # One trial with 8 failed questions, four trials with one success each.
    q = frame([("NCT03000001", "no", 1)] * 8 + [(f"NCT0310000{i}", "no", 0) for i in range(4)])
    one = frame([("NCT03200001", "no", 0)])
    by_question = model.predict(model.fit(q, features=[], l2=0.0), one).iloc[0][0]
    by_trial = model.predict(model.fit(q, features=[], l2=0.0, weighting="trial"), one).iloc[0][0]
    assert by_question == pytest.approx(4 / 12, abs=1e-6)
    assert by_trial == pytest.approx(4 / 5, abs=1e-6)


def test_unknown_weighting_is_refused():
    with pytest.raises(ValueError):
        model.fit(frame([("NCT01", "no", 0)]), weighting="arm")


def test_balanced_confidences_pick_the_answer_raised_above_its_base_rate():
    p = np.array([[0.6, 0.4], [0.8, 0.2]])
    out = model.balanced_confidences(p, [0.7, 0.3])
    assert out[0].argmax() == 1 and out[1].argmax() == 0
    assert out.sum(axis=1) == pytest.approx([1, 1])
