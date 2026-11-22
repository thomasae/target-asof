import datetime as dt

import pandas as pd
import pytest
from click.testing import CliRunner

from target_asof import audit, ingest, releases, schema, timeseries
from target_asof.cli import main
from target_asof.mcp_server import evidence_as_of
from target_asof.store import Store


# ---- releases -----------------------------------------------------------

def test_layout_switches_at_25_03():
    assert releases.dataset_path("24.09", "association_by_datatype_direct") == (
        "24.09/output/etl/parquet/associationByDatatypeDirect"
    )
    assert releases.dataset_path("25.03", "association_by_datatype_direct") == (
        "25.03/output/association_by_datatype_direct"
    )


def test_available_date_is_end_of_release_month():
    assert releases.available_date("23.12") == dt.date(2023, 12, 31)
    assert releases.available_date("24.02") == dt.date(2024, 2, 29)


def test_old_and_malformed_releases_are_refused():
    with pytest.raises(NotImplementedError):
        releases.dataset_path("19.11", "association_by_datatype_direct")
    with pytest.raises(ValueError):
        releases.parse_release("2023-12")


# ---- schema and timeseries ---------------------------------------------

def test_both_schemas_normalize_to_the_same_columns(unified, legacy_1912):
    assert list(schema.normalize(unified).columns) == schema.CANONICAL
    assert list(schema.normalize(legacy_1912).columns) == schema.CANONICAL
    assert schema.normalize(unified).loc[0, "datatype"] == "genetic_association"


def test_unknown_schema_fails_loudly():
    with pytest.raises(schema.SchemaError, match="Columns found"):
        schema.normalize(pd.DataFrame({"a": [1]}))


def test_explode_gives_one_row_per_year_and_skips_missing(unified):
    long = timeseries.explode(unified)
    assert len(long) == 3 + 2 + 1  # T3 has no timeseries
    assert set(long["year"]) == {2010, 2012, 2018, 2019, 2021, 2023}


def test_safe_year_never_includes_the_current_year():
    assert timeseries.safe_year(dt.date(2019, 6, 30)) == 2018
    assert timeseries.safe_year(dt.date(2019, 12, 31)) == 2019


# ---- store --------------------------------------------------------------

@pytest.fixture
def store(tmp_path, unified, legacy_1912):
    s = Store(tmp_path / "t.sqlite")
    s.add_reconstructed(timeseries.explode(unified), "26.09")
    s.add_archived(schema.normalize(legacy_1912), "21.11")
    return s


def test_reconstructed_as_of_uses_last_full_year(store):
    mid_2018 = store.reconstructed_as_of("T1", "D1", dt.date(2018, 7, 1))
    genetic = mid_2018.set_index("datatype").loc["genetic_association"]
    assert genetic["year"] == 2012 and genetic["score"] == 0.3  # 2018 entry not yet safe

    early_2019 = store.reconstructed_as_of("T1", "D1", dt.date(2019, 1, 1))
    assert early_2019.set_index("datatype").loc["genetic_association", "score"] == 0.6


def test_nothing_is_known_before_the_first_evidence(store):
    assert store.reconstructed_as_of("T2", "D1", dt.date(2020, 6, 1)).empty
    assert not store.reconstructed_as_of("T2", "D1", dt.date(2022, 6, 1)).empty


def test_archived_as_of_respects_release_date(store):
    assert store.archived_as_of("T1", "D1", dt.date(2021, 11, 29)).empty
    after = store.archived_as_of("T1", "D1", dt.date(2021, 12, 1))
    assert set(after["release"]) == {"21.11"} and len(after) == 2


# ---- audit --------------------------------------------------------------

def test_audit_separates_withdrawn_from_hindsight(tmp_path, unified, legacy_1912):
    s = Store(tmp_path / "a.sqlite")
    s.add_reconstructed(timeseries.explode(unified), "26.09")
    s.add_archived(schema.normalize(legacy_1912), "22.02")  # compared with year 2021
    result = audit.compare(s, "22.02").set_index("datatype")
    genetic = result.loc["genetic_association"]
    assert genetic["reconstructed_year"] == 2021
    assert genetic["n_both"] == 1            # T1/D1
    assert genetic["only_archived"] == 1     # T9/D1, later withdrawn
    assert genetic["only_reconstructed"] == 1  # T2/D1, dated 2021 but not in the release
    assert genetic["share_reconstructed_unseen"] == 0.5


def test_audit_needs_an_ingested_release(store):
    with pytest.raises(ValueError, match="not been ingested"):
        audit.compare(store, "23.12")


# ---- end to end through files and the CLI ---------------------------------

def test_cli_round_trip(tmp_path, unified, legacy_1912):
    new_dir, old_dir = tmp_path / "26.09", tmp_path / "22.02"
    new_dir.mkdir(), old_dir.mkdir()
    unified.to_json(new_dir / "part-0.jsonl", orient="records", lines=True)
    legacy_1912.to_json(old_dir / "part-0.jsonl", orient="records", lines=True)
    db = str(tmp_path / "cli.sqlite")
    run = CliRunner().invoke

    r = run(main, ["ingest-timeseries", str(new_dir), "--release", "26.09", "--db", db])
    assert r.exit_code == 0 and "Loaded 6 reconstructed rows" in r.output
    # Re-ingesting replaces instead of duplicating.
    run(main, ["ingest-timeseries", str(new_dir), "--release", "26.09", "--db", db])
    assert Store(db).con.execute("SELECT COUNT(*) FROM reconstructed").fetchone()[0] == 6

    r = run(main, ["ingest-release", str(old_dir), "--release", "22.02", "--db", db,
                   "--datatype", "genetic_association"])
    assert r.exit_code == 0 and "Loaded 2 archived rows" in r.output

    r = run(main, ["query", "--target", "T1", "--disease", "D1", "--date", "2023-01-15", "--db", db])
    assert r.exit_code == 0 and "genetic_association" in r.output and "22.02" in r.output

    r = run(main, ["audit", "--release", "22.02", "--db", db])
    assert r.exit_code == 0 and "only_reconstructed" in r.output

    answer = evidence_as_of("T1", "D1", "2023-01-15", db=db)
    assert answer["archived_releases_in_store"] == ["22.02"]
    assert {row["datatype"] for row in answer["reconstructed"]} == {"genetic_association", "literature"}


def test_ingest_timeseries_rejects_a_release_without_timeseries(tmp_path, legacy_1912):
    old_dir = tmp_path / "old"
    old_dir.mkdir()
    legacy_1912.to_json(old_dir / "part-0.jsonl", orient="records", lines=True)
    with pytest.raises(schema.SchemaError):
        ingest.ingest_timeseries(Store(tmp_path / "x.sqlite"), old_dir, "23.12")


def test_urls_command_prints_a_download_command():
    r = CliRunner().invoke(main, ["urls", "26.09"])
    assert r.exit_code == 0
    assert "rsync" in r.output and "26.09/output/association_by_datatype_direct" in r.output
