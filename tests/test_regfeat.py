import pandas as pd

from target_asof import model, regfeat

RECORD = {  # Made-up record in the registry's shape.
    "hasResults": True,
    "protocolSection": {
        "statusModule": {"overallStatus": "TERMINATED", "whyStopped": "futility"},
        "designModule": {"phases": ["PHASE2", "PHASE3"], "enrollmentInfo": {"count": 12, "type": "ACTUAL"},
                         "designInfo": {"allocation": "RANDOMIZED", "maskingInfo": {"masking": "QUADRUPLE"}}},
        "sponsorCollaboratorsModule": {"leadSponsor": {"class": "INDUSTRY"}},
        "armsInterventionsModule": {"armGroups": [{}, {}], "interventions": [{"type": "BIOLOGICAL"}]},
        "eligibilityModule": {"minimumAge": "6 Years", "healthyVolunteers": False},
        "contactsLocationsModule": {"locations": [{"country": "United States"}, {"country": "China"}]},
        "outcomesModule": {"primaryOutcomes": [{"measure": "Overall Survival"}]},
    },
    "derivedSection": {"conditionBrowseModule": {"ancestors": [{"term": "Neoplasms"}]}},
}


def test_trial_row_reads_design_fields():
    row = regfeat.trial_row("NCT1", RECORD)
    assert row["r_phase2"] == row["r_phase3"] == 1.0 and row["r_phase1"] == 0.0
    assert row["r_industry"] == row["r_double_blind"] == row["r_biological"] == row["r_children"] == 1.0
    assert row["r_us"] == row["r_china"] == 1.0 and row["r_open_label"] == 0.0
    assert sum(v for k, v in row.items() if k.startswith("a_")) == 1.0


def test_how_the_trial_ended_changes_nothing():
    ended = {**RECORD, "hasResults": False, "protocolSection": {
        **RECORD["protocolSection"], "statusModule": {"overallStatus": "COMPLETED"},
        "designModule": {**RECORD["protocolSection"]["designModule"], "enrollmentInfo": {"count": 900, "type": "ACTUAL"}}}}
    assert regfeat.trial_row("NCT1", ended) == regfeat.trial_row("NCT1", RECORD)


def test_attach_adds_question_and_genetics_columns_and_the_model_fits():
    trials = regfeat.trial_table({"NCT1": RECORD})
    q = pd.DataFrame({"nct_id": ["NCT1", "NCT1", "NCT2"], "support": ["yes", "yes", None],
                      "measure": ["Overall survival", "Number of adverse events", "Cmax"],
                      "category": ["Superiority"] * 3, "n_options": [2] * 3, "answer_idx": [0, 1, 1]})
    out = regfeat.attach(q, trials, [["X vs Placebo"], ["X vs Placebo"], ["X vs Y"]])
    assert out["q_primary"].tolist() == [1.0, 0.0, 0.0]
    assert out["q_safety"].tolist() == [0.0, 1.0, 0.0] and out["q_pk"].tolist() == [0.0, 0.0, 1.0]
    assert out["q_vs_placebo"].tolist() == [1.0, 1.0, 0.0]
    assert out["g_support_phase3"].tolist() == [1.0, 1.0, 0.0] and out["g_not_linked"].tolist() == [0.0, 0.0, 1.0]
    assert out["r_no_record"].tolist() == [0.0, 0.0, 1.0]
    feats = regfeat.STRUCTURED + regfeat.QUESTION + regfeat.GENETICS
    probs = model.predict(model.fit(out, features=feats, l2=10.0), out)
    assert all(abs(sum(p) - 1) < 1e-9 for p in probs)


def test_hashing_is_stable():
    assert regfeat.hashed(["neoplasms"], 96, "a_") == regfeat.hashed(["neoplasms"], 96, "a_")
    assert regfeat.tokens("Change from Baseline in HbA1c at Week 26") == ["hba1c"]
