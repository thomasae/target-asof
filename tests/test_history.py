"""Drug history from the store's trial links, and registry dates."""

import datetime as dt

import pandas as pd

from target_asof import history
from target_asof.store import Store


def _links(store, rows):
    store.con.executemany(
        "INSERT INTO trial_links (source_release, report_id, nct_id, trial_start_date, clinical_stage, "
        "overall_status, stop_reasons, drug_id, target_id, disease_id) VALUES ('26.09', ?, ?, ?, ?, ?, NULL, ?, 'T1', ?)",
        [(n.lower(), n, start, stage, status, drug, disease) for n, start, stage, status, drug, disease in rows])
    store.con.commit()


def test_drug_history_uses_only_trials_that_started_earlier(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    _links(store, [
        ("NCT00000001", "2015-01-01", "PHASE_4", "COMPLETED", "D1", "X"),     # earlier phase 4, same disease
        ("NCT00000002", "2012-01-01", "PHASE_3", "TERMINATED", "D1", "Y"),    # earlier phase 3, other disease
        ("NCT00000003", "2020-01-01", "PHASE_2", "COMPLETED", "D1", "X"),     # the trial asked about
        ("NCT00000004", "2022-01-01", "PHASE_4", "COMPLETED", "D2", "X"),     # later phase 4: must not count
        ("NCT00000005", "2020-06-01", "PHASE_2", "COMPLETED", "D2", "X"),
        ("NCT00000006", "2019-01-01", "PHASE_4", "COMPLETED", "D3", "Z"),     # marketed, other disease
        ("NCT00000007", "2021-01-01", "PHASE_2", "COMPLETED", "D3", "X"),
    ])
    asked = {"NCT00000003": dt.date(2020, 1, 1), "NCT00000005": dt.date(2020, 6, 1),
             "NCT00000007": None, "NCT09999999": dt.date(2020, 1, 1)}
    table = history.drug_history(store, asked).set_index("nct_id")
    assert table.loc["NCT00000003"].tolist() == [1.0, 1.0, 1.0]
    assert table.loc["NCT00000005"].tolist() == [0.0, 0.0, 0.0]
    assert table.loc["NCT00000007"].tolist() == [1.0, 0.0, 0.0]   # start date taken from the store
    assert table.loc["NCT09999999"].tolist() == [0.0, 0.0, 0.0]   # not in the store
    store.close()


def test_a_trial_does_not_count_as_its_own_history(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    _links(store, [("NCT00000001", "2015-01-01", "PHASE_4", "COMPLETED", "D1", "X")])
    table = history.drug_history(store, {"NCT00000001": dt.date(2016, 1, 1)})
    assert table[history.HISTORY].sum().sum() == 0
    store.close()


def test_registry_dates_and_delay():
    records = {
        "NCT1": {"protocolSection": {"statusModule": {
            "startDateStruct": {"date": "2019-03"}, "primaryCompletionDateStruct": {"date": "2020-01-15"},
            "resultsFirstSubmitDate": "2021-01-15"}}},
        "NCT2": {"protocolSection": {"statusModule": {"startDateStruct": {"date": "not a date"}}}},
    }
    table = history.registry_dates(records).set_index("nct_id")
    assert table.loc["NCT1", "start"] == dt.date(2019, 3, 1)
    assert 11.9 < table.loc["NCT1", "reporting_delay_months"] < 12.1
    assert table.loc["NCT2", "start"] is None
    assert pd.isna(table.loc["NCT2", "reporting_delay_months"])
