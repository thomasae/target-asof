"""Genetic support by data source and through parent and child disease terms."""

import json

import pandas as pd
import pytest

from target_asof import extras
from target_asof.schema import SchemaError
from target_asof.store import Store


def _store(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    rows = [  # nct, start, target, disease
        ("NCT00000001", "2020-06-01", "T1", "D_child"),
        ("NCT00000002", "2020-06-01", "T1", "D_parent"),
        ("NCT00000003", "2020-06-01", "T1", "D_own"),
        ("NCT00000004", "2015-06-01", "T1", "D_own"),       # started before the evidence existed
        ("NCT00000005", None, "T1", "D_own"),               # no start date: nothing can be dated
    ]
    store.con.executemany(
        "INSERT INTO trial_links (source_release, report_id, nct_id, trial_start_date, clinical_stage, overall_status, "
        "stop_reasons, drug_id, target_id, disease_id) VALUES ('26.09', 'r', ?, ?, 'PHASE_2', 'COMPLETED', NULL, 'DR', ?, ?)", rows)
    store.con.executemany(
        "INSERT INTO reconstructed (source_release, target_id, disease_id, datatype, year, score, novelty, yearly_evidence_count) "
        "VALUES ('26.09', 'T1', ?, 'genetic_association', ?, ?, 0, 1)",
        [("D_own", 2018, 0.5), ("D_parent", 2018, 0.4)])
    store.con.commit()
    return store


def _write(folder, rows):
    folder.mkdir()
    (folder / "part.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    return folder


def test_by_source_ingest_and_support_as_of_start(tmp_path):
    store = _store(tmp_path)
    series = lambda year: [{"year": year, "associationScore": 0.6, "novelty": 0.1, "yearlyEvidenceCount": 2}]
    path = _write(tmp_path / "by_source", [
        {"targetId": "T1", "diseaseId": "D_own", "aggregationType": "datasourceId", "aggregationValue": "gwas_credible_sets",
         "associationScore": 0.6, "evidenceCount": 2, "timeseries": series(2018)},
        {"targetId": "T1", "diseaseId": "D_own", "aggregationType": "datasourceId", "aggregationValue": "gene_burden",
         "associationScore": 0.6, "evidenceCount": 2, "timeseries": series(2022)},   # after every trial's start
        {"targetId": "T1", "diseaseId": "D_own", "aggregationType": "datasourceId", "aggregationValue": "europepmc",
         "associationScore": 0.6, "evidenceCount": 2, "timeseries": series(2010)},   # not a genetic source
    ])
    summary = extras.ingest_by_source(store, path, "26.09")
    assert summary["loaded"] == {"gwas_credible_sets": 1, "gene_burden": 1}
    assert summary["skipped_sources"] == {"europepmc": 1}
    assert store.con.execute("SELECT COUNT(*) FROM reconstructed").fetchone()[0] == 2   # by-datatype rows untouched
    table = extras.source_support(store, [f"NCT0000000{i}" for i in range(1, 6)]).set_index("nct_id")
    assert table.loc["NCT00000003"].tolist() == [1.0, 0.0, 0.0]   # GWAS known in 2018, burden only from 2022
    assert table.loc["NCT00000004"].tolist() == [0.0, 0.0, 0.0]   # started 2015
    assert table.loc["NCT00000005"].tolist() == [0.0, 0.0, 0.0]
    extras.ingest_by_source(store, path, "26.09")                  # loading twice does not double the rows
    assert store.con.execute("SELECT COUNT(*) FROM reconstructed_source").fetchone()[0] == 2
    store.close()


def test_by_source_ingest_refuses_a_by_datatype_table(tmp_path):
    store = _store(tmp_path)
    path = _write(tmp_path / "wrong", [
        {"targetId": "T1", "diseaseId": "D", "aggregationType": "datatypeId", "aggregationValue": "genetic_association",
         "associationScore": 0.6, "evidenceCount": 2, "timeseries": []}])
    with pytest.raises(SchemaError, match="by-datasource"):
        extras.ingest_by_source(store, path, "26.09")
    store.close()


def test_support_through_parent_and_child_terms(tmp_path):
    store = _store(tmp_path)
    path = _write(tmp_path / "disease", [
        {"id": "D_child", "parents": ["D_parent"]}, {"id": "D_parent", "parents": []},
        {"id": "D_own", "parents": ["D_parent"]}])
    assert extras.ingest_disease_parents(store, path, "26.09") == 2
    table = extras.related_support(store, [f"NCT0000000{i}" for i in range(1, 6)]).set_index("nct_id")
    assert table.loc["NCT00000001"].tolist() == [1.0, 0.0]   # evidence sits on the parent term
    assert table.loc["NCT00000002"].tolist() == [0.0, 0.0]   # own term has evidence, so no widening is counted
    assert table.loc["NCT00000003"].tolist() == [0.0, 0.0]
    assert table.loc["NCT00000004"].tolist() == [0.0, 0.0]   # nothing existed in 2014
    store.con.execute("DELETE FROM reconstructed WHERE disease_id = 'D_parent'")
    table = extras.related_support(store, ["NCT00000002"]).set_index("nct_id")
    assert table.loc["NCT00000002"].tolist() == [0.0, 1.0]   # now only a child term (D_own) has evidence
    store.close()


def test_disease_ingest_needs_the_parents_column(tmp_path):
    store = _store(tmp_path)
    path = _write(tmp_path / "disease", [{"id": "D", "name": "x"}])
    with pytest.raises(SchemaError, match="parents"):
        extras.ingest_disease_parents(store, path, "26.09")
    store.close()


def test_has_table(tmp_path):
    store = _store(tmp_path)
    assert not extras.has_table(store, "disease_parents")
    store.con.executescript(extras.DDL)
    assert not extras.has_table(store, "disease_parents")   # exists but empty
    store.con.execute("INSERT INTO disease_parents VALUES ('26.09', 'a', 'b')")
    assert extras.has_table(store, "disease_parents")
    assert isinstance(extras.source_support(store, []), pd.DataFrame)
    store.close()
