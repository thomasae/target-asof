import pandas as pd
import pytest
from click.testing import CliRunner

from target_asof import schema, timeseries, trials
from target_asof.cli import main
from target_asof.mcp_server import trial_evidence
from target_asof.store import Store


@pytest.fixture
def reports():
    """Shaped like clinical_report. Two spellings of the nested ids are accepted."""
    return pd.DataFrame(
        [
            {   # started 2016: T1/D1 genetics already existed (2012)
                "id": "nct00000001", "type": "INDICATION", "source": "AACT",
                "url": "https://clinicaltrials.gov/study/NCT00000001",
                "trialStartDate": "2016-05-01", "clinicalStage": "Phase II",
                "trialOverallStatus": "Completed", "trialStopReasonCategories": [],
                "drugs": [{"drugFromSource": "drug one", "drugId": "CHEMBL1"}],
                "diseases": [{"diseaseFromSource": "disease one", "diseaseId": "D1"}],
            },
            {   # started 2019: T2/D1 genetics only appeared in 2021
                "id": "report-xyz", "type": "INDICATION", "source": "AACT",
                "url": "https://clinicaltrials.gov/study/NCT00000002",
                "trialStartDate": "2019-03-01", "clinicalStage": "Phase III",
                "trialOverallStatus": "Terminated",
                "trialStopReasonCategories": ["Negative", "Business"],
                "drugs": [{"drugFromSource": "drug two", "drug": {"id": "CHEMBL2"}},
                          {"drugFromSource": "placebo", "drug": None}],
                "diseases": [{"diseaseFromSource": "disease one", "disease": {"id": "D1"}}],
            },
            {   # safety report: not an indication, must be dropped
                "id": "NCT00000003", "type": "SAFETY", "source": "AACT", "url": None,
                "trialStartDate": "2020-01-01", "clinicalStage": "Phase I",
                "trialOverallStatus": "Completed", "trialStopReasonCategories": [],
                "drugs": [{"drugFromSource": "drug one", "drugId": "CHEMBL1"}],
                "diseases": [{"diseaseFromSource": "nausea", "diseaseId": "D9"}],
            },
            {   # drug label, no NCT id: dropped
                "id": "label-1", "type": "INDICATION", "source": "DailyMed", "url": None,
                "trialStartDate": None, "clinicalStage": "Approval",
                "trialOverallStatus": None, "trialStopReasonCategories": [],
                "drugs": [{"drugFromSource": "drug one", "drugId": "CHEMBL1"}],
                "diseases": [{"diseaseFromSource": "disease one", "diseaseId": "D1"}],
            },
        ]
    )


@pytest.fixture
def moa():
    return pd.DataFrame(
        [
            {"chemblIds": ["CHEMBL1"], "targets": ["T1"], "actionType": "INHIBITOR"},
            {"chemblIds": ["CHEMBL2", "CHEMBL2B"], "targets": ["T2", "T5"], "actionType": "ANTAGONIST"},
        ]
    )


def test_reports_keep_only_indication_trials_with_an_nct_id(reports):
    long = trials.normalize_reports(reports)
    assert sorted(long["nct_id"]) == ["NCT00000001", "NCT00000002"]
    second = long[long["nct_id"] == "NCT00000002"].iloc[0]
    assert second["drug_id"] == "CHEMBL2" and second["disease_id"] == "D1"
    assert second["stop_reasons"] == "Negative;Business"


def test_unknown_report_schema_fails_loudly():
    with pytest.raises(schema.SchemaError, match="Columns present"):
        trials.normalize_reports(pd.DataFrame({"id": ["NCT00000001"], "foo": [1]}))


def test_moa_explodes_to_drug_target_pairs(moa):
    pairs = trials.normalize_moa(moa)
    assert len(pairs) == 1 + 4
    assert {"drug_id": "CHEMBL2B", "target_id": "T5"} in pairs.to_dict("records")


def test_link_and_features_flag_hindsight(tmp_path, unified, reports, moa):
    store = Store(tmp_path / "t.sqlite")
    store.add_reconstructed(timeseries.explode(unified), "26.09")
    links = trials.link(trials.normalize_reports(reports), trials.normalize_moa(moa))
    assert len(links) == 3  # trial 1 -> T1; trial 2 -> T2 and T5

    table = trials.features(store, links).set_index(["nct_id", "target_id"])
    first = table.loc[("NCT00000001", "T1")]
    assert first["asof_score"] == 0.3 and first["asof_year"] == 2012
    assert first["current_score"] == 0.8
    assert bool(first["known_at_start"]) and not bool(first["hindsight_only"])

    second = table.loc[("NCT00000002", "T2")]
    assert pd.isna(second["asof_score"]) and second["current_score"] == 0.4
    assert not bool(second["known_at_start"]) and bool(second["hindsight_only"])

    never = table.loc[("NCT00000002", "T5")]
    assert not bool(never["known_at_start"]) and not bool(never["hindsight_only"])


def test_cli_and_agent_tool_round_trip(tmp_path, unified, reports, moa):
    folders = {}
    for name, frame in {"assoc": unified, "reports": reports, "moa": moa}.items():
        folder = tmp_path / name
        folder.mkdir()
        frame.to_json(folder / "part-0.jsonl", orient="records", lines=True)
        folders[name] = str(folder)
    db = str(tmp_path / "cli.sqlite")
    run = CliRunner().invoke

    assert run(main, ["ingest-timeseries", folders["assoc"], "--release", "26.09", "--db", db]).exit_code == 0
    r = run(main, ["ingest-trials", "--reports", folders["reports"], "--moa", folders["moa"],
                   "--release", "26.09", "--db", db])
    assert r.exit_code == 0, r.output
    assert "3 trial-target-disease links covering 2 trials" in r.output

    r = run(main, ["trial", "NCT00000002", "--db", db])
    assert r.exit_code == 0 and "T2" in r.output and "True" in r.output

    r = run(main, ["trial", "NCT99999999", "--db", db])
    assert r.exit_code != 0 and "not in the store" in r.output

    out = tmp_path / "features.csv"
    r = run(main, ["trial-features", "--out", str(out), "--db", db])
    assert r.exit_code == 0 and "known at trial start: 1" in r.output
    assert "only in hindsight: 1" in r.output
    assert len(pd.read_csv(out)) == 3

    answer = trial_evidence("NCT00000001", db=db)
    assert answer["found"] and answer["trial_start_date"] == "2016-05-01"
    assert answer["genetic_evidence_at_trial_start"][0]["asof_score"] == pytest.approx(0.3)
    assert "current_score" not in answer["genetic_evidence_at_trial_start"][0]
    assert trial_evidence("NCT99999999", db=db)["found"] is False
