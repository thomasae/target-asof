import pandas as pd
import pytest

from target_asof import ctopen, features, model
from target_asof.store import Store

BENCH = {  # Made-up records in CT Open's shape.
    ("NCT03000001", "{'measure': 'a'}"): {
        "brief_title": "t1", "meta_label": "single_arm",
        "arms": "[{'label': 'X', 'type': 'EXPERIMENTAL'}, {'label': 'P', 'type': 'PLACEBO_COMPARATOR'}]",
        "question_list_of_lists": [["yes", "no"]], "answer_list_of_lists": ["no"]},
    ("NCT03000002", "{'measure': 'b'}"): {
        "brief_title": "t2", "meta_label": "single_arm",
        "arms": [{"label": "X", "type": "EXPERIMENTAL"}, {"label": "A", "type": "ACTIVE_COMPARATOR"}],
        "question_list_of_lists": [["yes", "no"]], "answer_list_of_lists": ["yes"]},
}


def links(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    rows = pd.DataFrame([
        {"report_id": "r1", "nct_id": "NCT03000001", "trial_start_date": "2018-01-01",
         "clinical_stage": "PHASE_3", "overall_status": "COMPLETED", "stop_reasons": None,
         "drug_id": "D1", "target_id": "T1", "disease_id": "E1"},
    ])
    store.replace_trial_links(rows, "26.09")
    store.close()
    return tmp_path / "s.sqlite"


def test_phase_groups():
    assert features.phase_group("PHASE_1_2") == "1"
    assert features.phase_group("PHASE_2_3") == "3"
    assert features.phase_group("APPROVAL") == "4"
    assert features.phase_group(None) == "unknown" and features.phase_group("UNKNOWN") == "unknown"


def test_arm_features_read_both_literal_strings_and_lists():
    arms = features.arm_features(BENCH).set_index("nct_id")
    assert arms.loc["NCT03000001"].tolist() == [True, False]
    assert arms.loc["NCT03000002"].tolist() == [False, True]


def test_build_attaches_features_and_fills_the_cache(tmp_path):
    db, cache = links(tmp_path), tmp_path / "cache.csv"
    q = features.build(BENCH, db, cache).set_index("nct_id")
    assert q.loc["NCT03000001", "phase"] == "3" and q.loc["NCT03000002", "phase"] == "unknown"
    assert q.loc["NCT03000002", "support"] == "none linked"
    assert bool(q.loc["NCT03000001", "placebo_control"]) is True
    # Second call needs no store at all.
    again = features.build(BENCH, None, cache).set_index("nct_id")
    assert again["phase"].tolist() == q["phase"].tolist()
    assert again["support"].tolist() == q["support"].tolist()


def test_an_older_support_only_cache_gets_its_phase_column(tmp_path):
    db, cache = links(tmp_path), tmp_path / "cache.csv"
    pd.DataFrame([{"nct_id": "NCT03000001", "support": "no", "max_asof_score": None,
                   "support_today": "no", "max_current_score": None}]).to_csv(cache, index=False)
    table = features.trial_table(["NCT03000001"], db, cache)
    assert table["phase"].tolist() == ["3"] and "phase" in pd.read_csv(cache).columns


def test_missing_store_is_reported_when_it_is_needed(tmp_path):
    with pytest.raises(FileNotFoundError):
        features.trial_table(["NCT09999999"], tmp_path / "absent.sqlite", tmp_path / "c.csv")


def test_status_and_stop_reasons_never_become_features(tmp_path):
    q = features.build(BENCH, links(tmp_path), tmp_path / "c.csv")
    assert not {"overall_status", "stop_reasons"} & set(q.columns)


def test_a_round_without_answers_still_builds_and_predicts(tmp_path):
    live = {k: {a: b for a, b in v.items() if a != "answer_list_of_lists"} for k, v in BENCH.items()}
    train = features.build(BENCH, links(tmp_path), tmp_path / "c.csv")
    q = features.build(live, None, tmp_path / "c.csv")
    assert q["answer_idx"].isna().all()
    m = model.fit(train, features=model.PHASE + model.COMPARATOR)
    probs = model.predict(m, q)
    assert all(abs(sum(p) - 1) < 1e-9 for p in probs)
    assert len(ctopen.predictions_from_frame(q.assign(confidences=probs))) == 2


def test_phase_feature_without_its_column_is_refused():
    q = pd.DataFrame([{"nct_id": "NCT03000001", "support": "no"}])
    with pytest.raises(ValueError):
        model.design(q, features=["phase_3"])


LIVE = {  # Made-up questions in the live JSON shape.
    "7": {"nctid": "NCT03000001", "question_type": "superiority",
          "outcome_measure": {"measure": "pain", "outcomeType": "primaryOutcomes"},
          "question_options": ["a) X has achieved ...", "b) X has not achieved ..."],
          "arms_info": [{"label": "X", "type": "EXPERIMENTAL"}, {"label": "P", "type": "PLACEBO_COMPARATOR"}]},
    "8": {"nctid": "nct03000002", "question_type": "non-inferiority", "outcome_measure": {"measure": "m"},
          "question_options": ["a) P worse", "b) X worse", "c) no difference"], "arms_info": []},
}


def test_live_round_builds_and_writes_letter_choices(tmp_path):
    import json
    q = features.build_live(LIVE, links(tmp_path), tmp_path / "c.csv")
    assert q["category"].tolist() == ["Superiority", "ComparativeEffect"]
    assert q["nct_id"].tolist() == ["NCT03000001", "NCT03000002"] and q.loc[0, "phase"] == "3"
    assert bool(q.loc[0, "placebo_control"]) is True and q.loc[0, "measure"] == "pain"
    q["choice_idx"] = [1, 2]
    ctopen.write_choices(q, tmp_path / "entry.json")
    assert json.loads((tmp_path / "entry.json").read_text()) == {"7": ["b"], "8": ["c"]}


def test_live_question_of_unknown_type_is_refused():
    bad = {"1": {**LIVE["7"], "question_type": "equivalence"}}
    with pytest.raises(ValueError):
        ctopen.live_questions(bad)


def test_choice_outside_the_options_is_refused(tmp_path):
    q = ctopen.live_questions(LIVE).assign(choice_idx=[2, 0])
    with pytest.raises(ValueError):
        ctopen.write_choices(q, tmp_path / "e.json")


def test_choose_rules_and_rare_answers():
    assert model.choose([0.6, 0.4], [0.7, 0.3], "most likely") == 0
    assert model.choose([0.6, 0.4], [0.7, 0.3], "balanced") == 1
    # A rare answer is never chosen, however much it is raised.
    assert model.choose([0.45, 0.2, 0.35], [0.40, 0.02, 0.58], "balanced") == 0
    with pytest.raises(ValueError):
        model.choose([0.5, 0.5], [0.5, 0.5], "coin")


def test_score_choices():
    q = pd.DataFrame({"category": ["Superiority"] * 4, "answer_idx": [0, 0, 1, 1], "choice_idx": [0, 1, 1, 1]})
    s = ctopen.score_choices(q)["Superiority"]
    assert s["Balanced_Accuracy"] == pytest.approx(0.75) and s["n"] == 4


def test_three_way_questions_are_scored_as_difference_against_none():
    # 47 "no difference", 6 "treatment won", 2 "treatment worse": Winter 2025's three-way answers.
    q = pd.DataFrame({"category": ["ComparativeEffect"] * 55, "answer_idx": [2] * 47 + [0] * 6 + [1] * 2})
    always_none = ctopen.score_choices(q.assign(choice_idx=2))["ComparativeEffect"]
    assert round(100 * always_none["Macro-F1"], 2) == 46.08       # the leaderboard's always-"no difference" row
    assert always_none["Balanced_Accuracy"] == 0.5
    wrong_direction = ctopen.score_choices(q.assign(choice_idx=[2] * 47 + [1] * 6 + [0] * 2))["ComparativeEffect"]
    assert wrong_direction["Macro-F1"] == 1.0                     # the direction of a difference is not scored
