import pickle

import pytest

from target_asof import ctopen, timeseries, trials
from target_asof.store import Store

YES = "The study arm A has achieved statistically significant improvements over the study arm B."
NO = "The study arm A has not achieved statistically significant improvements over the study arm B."
MET, NOT_MET = "This endpoint is met.", "This endpoint is not met."


def item(meta, options, answer):
    return {"meta_label": meta, "brief_title": "t",
            "question_list_of_lists": [options], "answer_list_of_lists": [answer]}


def ep(name):
    return str({"measure": name, "outcome_type": "primaryOutcomes"})


@pytest.fixture
def train():
    """Trial 1 (genetic support at start) succeeds, trial 2 (none) fails. Made-up data."""
    return {
        ("NCT00000001", ep("m1")): item("single_arm", [YES, NO], YES),
        ("NCT00000001", ep("m2")): item("single_arm", [YES, NO], YES),
        ("NCT00000002", ep("m1")): item("single_arm", [YES, NO], NO),
        ("NCT00000002", ep("m2")): item("single_arm", [YES, NO], NO),
        ("NCT00000002", ep("m3")): item("single_arm", [YES, NO], NO),
        ("NCT00000009", ep("m1")): item("no_arm", [MET, NOT_MET], MET),
    }


@pytest.fixture
def test_set():
    return {
        ("NCT00000001", ep("x")): item("single_arm", [YES, NO], YES),
        ("NCT00000002", ep("x")): item("single_arm", [YES, NO], NO),
    }


def test_questions_table_and_categories(train):
    q = ctopen.questions(train)
    assert len(q) == 6
    assert set(q["category"]) == {"Superiority", "Endpoint"}
    assert q.loc[q["nct_id"] == "NCT00000002", "answer_idx"].tolist() == [1, 1, 1]
    assert q["measure"].iloc[0] == "m1"
    assert ctopen.category("distinguishable_arm", 3) == "ComparativeEffect"
    with pytest.raises(ValueError):
        ctopen.category("no_arm", 3)


def test_prediction_format_round_trip():
    text = ctopen.format_prediction([3, 7], "because")
    assert text.startswith("DECISION: (3.0000, 7.0000)") and "REASON: because" in text
    assert ctopen.parse_prediction(text) == pytest.approx([0.3, 0.7])
    assert ctopen.parse_prediction("**DECISION:** (0.2, 0.2, 0.6)\nREASON: x") == pytest.approx([0.2, 0.2, 0.6])
    with pytest.raises(ValueError):
        ctopen.format_prediction([0, 0])


def test_score_matches_hand_calculation(test_set):
    key1, key2 = [(n, e, 0) for n, e in test_set]
    perfect = {key1: ctopen.format_prediction([0.9, 0.1]), key2: ctopen.format_prediction([0.2, 0.8])}
    s = ctopen.score(perfect, test_set)
    assert s["Superiority"]["Weighted_Accuracy"] == 1.0 and s["Superiority"]["Macro-F1"] == 1.0
    always_yes = {key1: ctopen.format_prediction([0.9, 0.1]), key2: ctopen.format_prediction([0.9, 0.1])}
    s = ctopen.score(always_yes, test_set)
    assert s["Superiority"]["Weighted_Accuracy"] == 0.5
    assert s["Superiority"]["Macro-F1"] == pytest.approx((2 / 3 + 0) / 2)
    with pytest.raises(KeyError):
        ctopen.score({("NCT404", "e", 0): "DECISION: (1, 1)"}, test_set)


def test_safe_loader_reads_data_and_refuses_code(tmp_path, train):
    good = tmp_path / "good.pickle"
    good.write_bytes(pickle.dumps(train))
    assert ctopen.load(good) == train

    class Evil:
        def __reduce__(self):
            return (print, ("this must never run",))

    bad = tmp_path / "bad.pickle"
    bad.write_bytes(pickle.dumps({"x": Evil()}))
    with pytest.raises(pickle.UnpicklingError, match="Only plain data"):
        ctopen.load(bad)


def test_genetics_baseline_beats_prior_when_support_matters(tmp_path, unified, train, test_set):
    import pandas as pd
    reports = pd.DataFrame([
        {"id": "NCT00000001", "type": "INDICATION", "url": None, "trialStartDate": "2016-05-01",
         "drugs": [{"drugId": "CHEMBL1"}], "diseases": [{"diseaseId": "D1"}]},
        {"id": "NCT00000002", "type": "INDICATION", "url": None, "trialStartDate": "2019-03-01",
         "drugs": [{"drugId": "CHEMBL2"}], "diseases": [{"diseaseId": "D1"}]},
    ])
    moa = pd.DataFrame([{"chemblIds": ["CHEMBL1"], "targets": ["T1"]},
                        {"chemblIds": ["CHEMBL2"], "targets": ["T2"]}])
    store = Store(tmp_path / "g.sqlite")
    store.add_reconstructed(timeseries.explode(unified), "26.09")
    store.replace_trial_links(trials.link(trials.normalize_reports(reports), trials.normalize_moa(moa)), "26.09")

    support = ctopen.genetic_support(store, ["NCT00000001", "NCT00000002", "NCT00000009"])
    assert dict(zip(support["nct_id"], support["support"])) == {
        "NCT00000001": "yes", "NCT00000002": "no", "NCT00000009": "none linked"}
    today = dict(zip(support["nct_id"], support["support_today"]))
    assert today["NCT00000001"] == "yes" and today["NCT00000009"] == "none linked"

    prior = ctopen.score(ctopen.prior_baseline(train, test_set), test_set)
    genetic = ctopen.score(ctopen.genetics_baseline(train, test_set, store), test_set)
    assert prior["Superiority"]["Weighted_Accuracy"] == 0.5
    assert genetic["Superiority"]["Weighted_Accuracy"] == 1.0
    assert genetic["overall"]["Cross_Entropy"] < prior["overall"]["Cross_Entropy"]

    out = tmp_path / "pred.pickle"
    ctopen.write_predictions(ctopen.genetics_baseline(train, test_set, store), out)
    assert len(ctopen.load(out)) == 2


def test_cli_summary_and_baseline(tmp_path, train, test_set):
    from click.testing import CliRunner
    from target_asof.cli import main
    tr, te, out = tmp_path / "train.pickle", tmp_path / "test.pickle", tmp_path / "p.pickle"
    tr.write_bytes(pickle.dumps(train)); te.write_bytes(pickle.dumps(test_set))
    r = CliRunner().invoke(main, ["ctopen-summary", str(tr)])
    assert r.exit_code == 0 and "Trials: 3   Questions: 6" in r.output
    r = CliRunner().invoke(main, ["ctopen-baseline", "--train", str(tr), "--test", str(te), "--out", str(out)])
    assert r.exit_code == 0, r.output
    assert "Answer frequencies only" in r.output and "Wrote 2 predictions" in r.output
